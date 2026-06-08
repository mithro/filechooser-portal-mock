# SPDX-License-Identifier: Apache-2.0
"""Run the portal in-process (:func:`run_portal`) or as a managed subprocess
(:func:`serve`).

Only :func:`run_portal` touches GLib/pydbus, and it imports them lazily. The
:func:`serve` context manager and :class:`Portal` handle are pure subprocess
management, so importing this module never pulls in the desktop stack.
"""
from __future__ import annotations

import contextlib
import logging
import os
import select
import subprocess
import sys
import time
from dataclasses import dataclass

from .constants import (
    BUS_NAME,
    DEFAULT_RESPONSE_DELAY_MS,
    DEFAULT_VERSION,
    OBJECT_PATH,
    READY_SENTINEL,
)
from .session import isolated_dbus_session

log = logging.getLogger("filechooser_portal")

__all__ = ["run_portal", "serve", "Portal"]


def run_portal(portal, *, bus_address=None, on_ready=None):
    """Publish *portal* and run the GLib main loop until SIGINT/SIGTERM.

    Blocks. Returns ``0`` on clean shutdown. *on_ready* (if given) is called
    once the well-known name is actually owned. This is what the CLI runs.
    """
    import signal as signalmod

    from gi.repository import GLib
    from pydbus import SessionBus

    if bus_address:
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = bus_address
    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        raise RuntimeError(
            "no D-Bus session bus available: pass bus_address, set "
            "DBUS_SESSION_BUS_ADDRESS, or use an isolated bus"
        )

    bus = SessionBus()
    portal._bind(bus)
    publication = bus.publish(BUS_NAME, (OBJECT_PATH, portal))
    log.info("published %s at %s", BUS_NAME, OBJECT_PATH)

    loop = GLib.MainLoop()

    def _quit(signum, _frame):
        log.info("received signal %s; stopping portal", signum)
        loop.quit()

    signalmod.signal(signalmod.SIGTERM, _quit)
    signalmod.signal(signalmod.SIGINT, _quit)

    # Readiness is signalled only once the name is owned. pydbus acquires the
    # name asynchronously inside the loop, so poll rather than assume.
    def _check_ready():
        if _name_has_owner(bus, BUS_NAME):
            log.info("portal ready; owns %s", BUS_NAME)
            if on_ready is not None:
                try:
                    on_ready()
                except Exception:
                    log.exception("on_ready callback failed; stopping portal")
                    loop.quit()
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    GLib.timeout_add(10, _check_ready)

    try:
        loop.run()
    finally:
        with contextlib.suppress(Exception):
            publication.unpublish()
    return 0


def _name_has_owner(bus, name):
    from gi.repository import GLib

    reply = bus.con.call_sync(
        "org.freedesktop.DBus",
        "/org/freedesktop/DBus",
        "org.freedesktop.DBus",
        "NameHasOwner",
        GLib.Variant("(s)", (name,)),
        GLib.VariantType("(b)"),
        0,
        1000,
        None,
    )
    return bool(reply.unpack()[0])


@dataclass
class Portal:
    """Handle to a running portal subprocess started by :func:`serve`."""

    bus_address: str
    proc: "subprocess.Popen"

    @property
    def env(self):
        """A copy of ``os.environ`` pointing apps at this portal's bus."""
        return {**os.environ, "DBUS_SESSION_BUS_ADDRESS": self.bus_address}


@contextlib.contextmanager
def serve(*paths, cancel=False, error=False, bus_address=None, isolated=None,
          version=DEFAULT_VERSION, response_delay_ms=DEFAULT_RESPONSE_DELAY_MS,
          ready_timeout=30.0, python=None):
    """Start a mock portal as a subprocess and yield a :class:`Portal`.

    Give exactly one answer mode: one or more *paths* (success),
    ``cancel=True``, or ``error=True``. If *bus_address* is omitted, a private
    bus is started automatically and torn down on exit.
    """
    if sum([bool(paths), bool(cancel), bool(error)]) != 1:
        raise ValueError("provide exactly one of: paths, cancel=True, error=True")

    args = []
    if cancel:
        args.append("--cancel")
    elif error:
        args.append("--error")
    else:
        args.extend(os.fspath(p) for p in paths)
    if version != DEFAULT_VERSION:
        args += ["--portal-version", str(version)]
    if response_delay_ms != DEFAULT_RESPONSE_DELAY_MS:
        args += ["--response-delay-ms", str(response_delay_ms)]

    with contextlib.ExitStack() as stack:
        if bus_address is not None:
            if isolated is True:
                raise ValueError("isolated=True conflicts with an explicit bus_address")
        else:
            if isolated is False:
                raise ValueError("isolated=False requires an explicit bus_address")
            bus_address = stack.enter_context(isolated_dbus_session())
        env = {**os.environ, "DBUS_SESSION_BUS_ADDRESS": bus_address}
        cmd = [python or sys.executable, "-m", "filechooser_portal", *args]
        log.debug("starting portal subprocess: %s", cmd)
        # stdout is piped for the readiness handshake; stderr is inherited so
        # logs stay visible and never block on a full pipe.
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True, env=env)
        stack.callback(_terminate, proc)
        _wait_for_ready(proc, ready_timeout)
        yield Portal(bus_address=bus_address, proc=proc)


def _wait_for_ready(proc, timeout):
    deadline = time.monotonic() + timeout
    while True:
        if proc.poll() is not None:
            raise RuntimeError(
                f"portal exited (code {proc.returncode}) before becoming ready"
            )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"portal did not become ready within {timeout}s")
        readable, _, _ = select.select([proc.stdout], [], [], min(remaining, 0.5))
        if not readable:
            continue
        line = proc.stdout.readline()
        if line == "":  # EOF: the next poll() will report the exit
            continue
        if line.strip() == READY_SENTINEL:
            return


def _terminate(proc):
    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    finally:
        # Close the stdout pipe deterministically rather than relying on GC.
        if proc.stdout is not None:
            with contextlib.suppress(Exception):
                proc.stdout.close()
