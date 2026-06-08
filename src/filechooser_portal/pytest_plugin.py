# SPDX-License-Identifier: Apache-2.0
"""pytest plugin exposing the ``file_chooser_portal`` fixture.

Registered via the ``pytest11`` entry point, so it is available automatically
in any project that installs this package. Importing it does not require GLib;
the desktop stack lives in the portal subprocess that the fixture starts.
"""
from __future__ import annotations

import contextlib

import pytest

from .runner import serve


@pytest.fixture
def file_chooser_portal():
    """Factory fixture that starts mock file-chooser portals.

    The returned callable accepts the same arguments as
    :func:`filechooser_portal.serve` and returns a running ``Portal``. Every
    portal it starts is torn down at the end of the test::

        def test_load_unpacked(file_chooser_portal):
            portal = file_chooser_portal("/abs/path/to/extension")
            launch_chrome(env=portal.env)  # DBUS_SESSION_BUS_ADDRESS set
    """
    with contextlib.ExitStack() as stack:
        def factory(*paths, **kwargs):
            return stack.enter_context(serve(*paths, **kwargs))

        yield factory
