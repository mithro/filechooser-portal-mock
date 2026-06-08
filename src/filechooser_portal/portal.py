# SPDX-License-Identifier: Apache-2.0
"""The mock ``org.freedesktop.portal.Desktop`` FileChooser service.

A faithful, intentionally small re-implementation of the parts of
xdg-desktop-portal that a GUI/browser application exercises when it opens a
native file dialog through the portal D-Bus API. Instead of showing a real
dialog, it answers immediately with a pre-configured :class:`Response`.

It uses **pydbus** rather than dbus-python: in subprocess contexts (the normal
way this tool is used) dbus-python's GLib main-loop integration fails to deliver
method replies, whereas pydbus works reliably. See ``docs/protocol.md``.
"""
from __future__ import annotations

import contextlib
import logging
import os
from typing import Callable, Union

from pydbus.generic import signal as _dbus_signal

from .constants import DEFAULT_RESPONSE_DELAY_MS, DEFAULT_VERSION, OBJECT_PATH
from .responses import Response

log = logging.getLogger("filechooser_portal")

#: An answer may be a Response, a path (sugar for ``Response.select(path)``), or
#: a callable ``(method, parent_window, title, options) -> Response``.
AnswerCallable = Callable[[str, str, str, dict], Response]
Answer = Union[Response, str, os.PathLike, AnswerCallable]

__all__ = ["FileChooserPortal"]

_PORTAL_XML = """
<node>
  <interface name='org.freedesktop.portal.FileChooser'>
    <method name='OpenFile'>
      <arg type='s' name='parent_window' direction='in'/>
      <arg type='s' name='title' direction='in'/>
      <arg type='a{sv}' name='options' direction='in'/>
      <arg type='o' name='handle' direction='out'/>
    </method>
    <method name='SaveFile'>
      <arg type='s' name='parent_window' direction='in'/>
      <arg type='s' name='title' direction='in'/>
      <arg type='a{sv}' name='options' direction='in'/>
      <arg type='o' name='handle' direction='out'/>
    </method>
    <property name='version' type='u' access='read'/>
  </interface>
  <interface name='org.freedesktop.portal.Settings'>
    <method name='Read'>
      <arg type='s' name='namespace' direction='in'/>
      <arg type='s' name='key' direction='in'/>
      <arg type='v' name='value' direction='out'/>
    </method>
    <method name='ReadAll'>
      <arg type='as' name='namespaces' direction='in'/>
      <arg type='a{sa{sv}}' name='value' direction='out'/>
    </method>
  </interface>
</node>
"""

_REQUEST_XML = """
<node>
  <interface name='org.freedesktop.portal.Request'>
    <method name='Close'/>
    <signal name='Response'>
      <arg type='u' name='response'/>
      <arg type='a{sv}' name='results'/>
    </signal>
  </interface>
</node>
"""


class _Request:
    """A portal Request object; emits the Response signal once, after a delay."""

    dbus = _REQUEST_XML
    # pydbus wires a class-attribute signal to the object's D-Bus signal.
    Response = _dbus_signal()

    def __init__(self, path, response, delay_ms, on_done=None):
        self.path = path
        self._response = response
        self._delay_ms = delay_ms
        self._on_done = on_done
        self._registration = None

    def Close(self):  # noqa: N802 - D-Bus method name
        """Client requested cancellation; nothing to clean up in the mock."""
        log.debug("Request.Close() on %s", self.path)

    def activate(self, registration):
        """Record the bus registration and schedule the delayed Response."""
        from gi.repository import GLib

        self._registration = registration
        GLib.timeout_add(self._delay_ms, self._emit)

    def _emit(self):
        from gi.repository import GLib

        results = {"uris": GLib.Variant("as", list(self._response.uris))}
        for key, value in self._response.extra.items():
            if isinstance(value, GLib.Variant):
                results[key] = value
            else:
                log.warning("ignoring extra result %r: not a GLib.Variant", key)
        try:
            self.Response(self._response.code, results)
            log.info("Response: code=%s uris=%s",
                     self._response.code, list(self._response.uris))
        except Exception:
            log.exception("failed to emit Response on %s", self.path)
        finally:
            # Unregister this request's object and drop our reference, so a
            # long-running portal does not leak a D-Bus registration and a
            # signal subscription for every dialog it serves.
            if self._registration is not None:
                with contextlib.suppress(Exception):
                    self._registration.unregister()
                self._registration = None
            if self._on_done is not None:
                with contextlib.suppress(Exception):
                    self._on_done(self)
        return GLib.SOURCE_REMOVE


class FileChooserPortal:
    """Mock portal serving FileChooser plus a minimal Settings interface.

    *answer* may be a :class:`Response`, a path (sugar for
    ``Response.select(path)``), or a callable
    ``(method, parent_window, title, options) -> Response`` evaluated per
    request. For richer behavior, subclass and override :meth:`on_open_file`
    and/or :meth:`on_save_file`.
    """

    dbus = _PORTAL_XML

    def __init__(self, answer=None, *, version=DEFAULT_VERSION,
                 response_delay_ms=DEFAULT_RESPONSE_DELAY_MS, color_scheme=0):
        self._answer = answer
        self._version = int(version)
        self._delay_ms = int(response_delay_ms)
        self._color_scheme = int(color_scheme)
        self._bus = None
        self._count = 0
        self._requests = []  # keep references until each signal has fired

    def _bind(self, bus):
        """Attach the pydbus bus used to register per-request objects."""
        self._bus = bus

    # -- behavior hooks: override for dynamic answers -----------------------
    def on_open_file(self, parent_window, title, options):
        """Return the :class:`Response` for an ``OpenFile`` request."""
        return self._resolve("OpenFile", parent_window, title, options)

    def on_save_file(self, parent_window, title, options):
        """Return the :class:`Response` for a ``SaveFile`` request."""
        return self._resolve("SaveFile", parent_window, title, options)

    def _resolve(self, method, parent_window, title, options):
        answer = self._answer
        if answer is None:
            raise RuntimeError(
                "no answer configured: pass answer=... or override "
                "on_open_file()/on_save_file()"
            )
        if isinstance(answer, Response):
            return answer
        if callable(answer):
            return answer(method, parent_window, title, options)
        return Response.select(answer)

    # -- D-Bus: FileChooser -------------------------------------------------
    def OpenFile(self, parent_window, title, options):  # noqa: N802
        return self._dispatch("OpenFile", self.on_open_file,
                              parent_window, title, options)

    def SaveFile(self, parent_window, title, options):  # noqa: N802
        return self._dispatch("SaveFile", self.on_save_file,
                              parent_window, title, options)

    def _dispatch(self, method, hook, parent_window, title, options):
        self._count += 1
        handle = f"{OBJECT_PATH}/request/{os.getpid()}_{self._count}"
        log.info("%s(parent=%r title=%r) -> %s",
                 method, parent_window, title, handle)
        try:
            response = hook(parent_window, title, options)
        except Exception:
            log.exception("answer hook failed; responding with error")
            response = Response.error()
        if self._bus is None:
            log.error("portal not bound to a bus; cannot emit Response")
            return handle
        request = _Request(handle, response, self._delay_ms,
                           on_done=self._requests.remove)
        self._requests.append(request)
        registration = self._bus.register_object(handle, request, None)
        request.activate(registration)
        return handle

    @property
    def version(self):
        """FileChooser interface version (D-Bus property)."""
        return self._version

    # -- D-Bus: Settings ----------------------------------------------------
    def Read(self, namespace, key):  # noqa: N802
        """Return a Settings value.

        Only ``org.freedesktop.appearance`` ``color-scheme`` is meaningful; any
        other key returns ``uint32 0``. A real portal raises NotFound for
        unknown keys, but returning 0 is enough for the probes applications make
        during portal-availability checks.
        """
        from gi.repository import GLib

        log.debug("Settings.Read(%s, %s)", namespace, key)
        if namespace == "org.freedesktop.appearance" and key == "color-scheme":
            return GLib.Variant("u", self._color_scheme)
        return GLib.Variant("u", 0)

    def ReadAll(self, namespaces):  # noqa: N802
        log.debug("Settings.ReadAll(%s)", namespaces)
        return {}
