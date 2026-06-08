# SPDX-License-Identifier: Apache-2.0
"""filechooser-portal-mock -- a mock xdg-desktop-portal FileChooser service.

Public API::

    from filechooser_portal import (
        FileChooserPortal,        # the D-Bus service object (subclass to extend)
        Response,                 # what the portal hands back
        run_portal,               # blocking: publish + run the GLib loop
        serve,                    # context manager: portal as a subprocess
        isolated_dbus_session,    # context manager: a private D-Bus session
    )

``FileChooserPortal`` is imported lazily (it pulls in GLib/pydbus) so that
``import filechooser_portal`` and the ``serve``/CLI/pytest paths work without a
desktop stack in the consumer's own process.
"""
from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version

try:
    __version__ = _pkg_version("filechooser-portal-mock")
except PackageNotFoundError:  # running from a source tree without an install
    __version__ = "0+unknown"

from .constants import BUS_NAME, OBJECT_PATH
from .responses import CANCELLED, ENDED, SUCCESS, Response, path_to_uri
from .runner import Portal, run_portal, serve
from .session import isolated_dbus_session, start_dbus_session

__all__ = [
    "__version__",
    "FileChooserPortal",
    "Response",
    "SUCCESS",
    "CANCELLED",
    "ENDED",
    "path_to_uri",
    "run_portal",
    "serve",
    "Portal",
    "isolated_dbus_session",
    "start_dbus_session",
    "BUS_NAME",
    "OBJECT_PATH",
]


def __getattr__(name):
    # Lazy import: keep GLib/pydbus out of `import filechooser_portal`.
    if name == "FileChooserPortal":
        from .portal import FileChooserPortal

        return FileChooserPortal
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
