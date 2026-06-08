# SPDX-License-Identifier: Apache-2.0
"""Shared constants.

This module deliberately has no GLib/D-Bus imports so it is safe to import from
anywhere, including the lightweight (subprocess-only) code paths.
"""
from __future__ import annotations

#: Well-known bus name of the real xdg-desktop-portal service that we mock.
BUS_NAME = "org.freedesktop.portal.Desktop"
#: Object path of the portal "Desktop" object.
OBJECT_PATH = "/org/freedesktop/portal/desktop"

#: FileChooser interface version advertised by default.
DEFAULT_VERSION = 4

#: Delay, in milliseconds, between receiving a request and emitting its Response
#: signal. This gives the client time to subscribe to the signal on the returned
#: request handle. It is load-bearing, not a hack -- see docs/protocol.md.
DEFAULT_RESPONSE_DELAY_MS = 100

#: Printed to stdout (flushed) once the portal owns the bus name. A
#: machine-readable readiness handshake for subprocess consumers.
READY_SENTINEL = "FILECHOOSER_PORTAL_READY"

#: Prefix of the stdout line carrying the address of a self-started isolated bus
#: (only emitted in ``--isolated-bus`` mode).
BUS_ADDRESS_PREFIX = "DBUS_SESSION_BUS_ADDRESS="
