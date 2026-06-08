#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Example: a portal with dynamic, per-request behavior.

The CLI answers every dialog with the same preset path. When you need the
answer to depend on the request, write a small Python script like this one:
subclass ``FileChooserPortal`` (or pass a callable answer) and run it.

Run it directly to serve on a private bus:

    python examples/dynamic_portal.py /path/to/extension

It prints the bus address and a readiness line, then serves until interrupted.
Point your application at the printed ``DBUS_SESSION_BUS_ADDRESS``.
"""
from __future__ import annotations

import sys

from filechooser_portal import FileChooserPortal, Response, isolated_dbus_session, run_portal
from filechooser_portal.constants import BUS_ADDRESS_PREFIX, READY_SENTINEL


class TitleAwarePortal(FileChooserPortal):
    """Answer differently depending on what the dialog is asking for."""

    def __init__(self, extension_path, upload_path):
        super().__init__()
        self._extension_path = extension_path
        self._upload_path = upload_path

    def on_open_file(self, parent_window, title, options):
        title_l = (title or "").lower()
        if "extension" in title_l or "unpacked" in title_l:
            return Response.select(self._extension_path)
        if "upload" in title_l or "choose file" in title_l:
            return Response.select(self._upload_path)
        # Unknown dialog: behave as if the user cancelled.
        return Response.cancel()

    def on_save_file(self, parent_window, title, options):
        # Always "save" to the upload path in this toy example.
        return Response.select(self._upload_path)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    extension_path = argv[0] if argv else "/path/to/extension"
    upload_path = argv[1] if len(argv) > 1 else extension_path

    portal = TitleAwarePortal(extension_path, upload_path)

    # Equivalent one-off form without a subclass:
    #   portal = FileChooserPortal(
    #       lambda method, parent, title, opts: Response.select(extension_path)
    #   )

    with isolated_dbus_session() as bus_address:
        print(f"{BUS_ADDRESS_PREFIX}{bus_address}", flush=True)

        def on_ready():
            print(READY_SENTINEL, flush=True)

        return run_portal(portal, bus_address=bus_address, on_ready=on_ready)


if __name__ == "__main__":
    raise SystemExit(main())
