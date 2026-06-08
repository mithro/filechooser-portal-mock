# SPDX-License-Identifier: Apache-2.0
"""Spawn and tear down a private (isolated) D-Bus session bus.

You cannot own the ``org.freedesktop.portal.Desktop`` name on a real session
bus, so the mock portal must run on a private bus. These helpers start a
short-lived ``dbus-daemon`` for that purpose. No GLib/D-Bus bindings are needed
here -- this is pure subprocess management.
"""
from __future__ import annotations

import contextlib
import shutil
import subprocess

__all__ = ["start_dbus_session", "isolated_dbus_session"]


def start_dbus_session():
    """Start a private session ``dbus-daemon``.

    Returns ``(process, address)`` where *address* is the value to assign to
    ``DBUS_SESSION_BUS_ADDRESS``. The caller is responsible for terminating the
    process (use :func:`isolated_dbus_session` to do that automatically).
    """
    daemon = shutil.which("dbus-daemon")
    if daemon is None:
        raise RuntimeError(
            "dbus-daemon not found on PATH; install it (e.g. `apt install dbus`)"
        )
    # --nofork keeps the daemon as our child so it dies with us; --print-address
    # writes the bus address as the first line of stdout. stderr is inherited so
    # daemon diagnostics stay visible and never block on a full pipe.
    proc = subprocess.Popen(
        [daemon, "--session", "--print-address", "--nofork"],
        stdout=subprocess.PIPE,
        text=True,
    )
    address = proc.stdout.readline().strip()
    # We only need the address line; close our read end so the daemon can never
    # block on a full stdout pipe later in its life.
    proc.stdout.close()
    if not address:
        proc.kill()
        proc.wait()
        raise RuntimeError("dbus-daemon exited without printing a bus address")
    return proc, address


@contextlib.contextmanager
def isolated_dbus_session():
    """Context manager yielding the address of a private session bus.

    The bus is torn down on exit::

        with isolated_dbus_session() as address:
            ...  # DBUS_SESSION_BUS_ADDRESS=address
    """
    proc, address = start_dbus_session()
    try:
        yield address
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
