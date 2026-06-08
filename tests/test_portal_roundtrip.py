# SPDX-License-Identifier: Apache-2.0
"""End-to-end D-Bus round-trip tests: the test process acts as the client.

These exercise the real ``OpenFile``/``SaveFile`` -> ``Response`` signal flow
over a private bus. They need no X display and no browser.
"""
from __future__ import annotations

import os

import pytest

from filechooser_portal import serve
from filechooser_portal.constants import BUS_NAME, OBJECT_PATH

pytest.importorskip("gi", reason="PyGObject required for the client side")
pytest.importorskip("pydbus", reason="pydbus required for the client side")


def _roundtrip(bus_address, method="OpenFile", timeout_ms=6000):
    """Drive one file-dialog request against the portal and return its result."""
    import pydbus
    from gi.repository import GLib

    try:
        bus = pydbus.connect(bus_address)
    except Exception:
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = bus_address
        bus = pydbus.SessionBus()

    proxy = bus.get(BUS_NAME, OBJECT_PATH)
    handle = getattr(proxy, method)("", "Select", {})

    request = bus.get(BUS_NAME, handle)
    captured = {}
    loop = GLib.MainLoop()

    def on_response(code, results):
        captured["code"] = code
        captured["uris"] = list(results.get("uris", []))
        loop.quit()

    request.Response.connect(on_response)
    GLib.timeout_add(timeout_ms, loop.quit)  # safety net so we never hang
    loop.run()
    return captured


def test_open_file_returns_selected_path(tmp_path):
    target = tmp_path / "extension"
    target.mkdir()
    with serve(str(target), response_delay_ms=400) as portal:
        result = _roundtrip(portal.bus_address, "OpenFile")
    assert result.get("code") == 0
    assert result.get("uris") == [target.as_uri()]


def test_save_file_returns_selected_path(tmp_path):
    target = tmp_path / "out.txt"  # need not exist for a save dialog
    with serve(str(target), response_delay_ms=400) as portal:
        result = _roundtrip(portal.bus_address, "SaveFile")
    assert result.get("code") == 0
    assert result.get("uris") == [target.as_uri()]


def test_multiple_paths_are_returned_in_order(tmp_path):
    first = tmp_path / "a"
    first.mkdir()
    second = tmp_path / "b"
    second.mkdir()
    with serve(str(first), str(second), response_delay_ms=400) as portal:
        result = _roundtrip(portal.bus_address, "OpenFile")
    assert result.get("code") == 0
    assert result.get("uris") == [first.as_uri(), second.as_uri()]


def test_cancel_reports_code_one():
    with serve(cancel=True, response_delay_ms=400) as portal:
        result = _roundtrip(portal.bus_address, "OpenFile")
    assert result.get("code") == 1
    assert result.get("uris") == []


def test_error_reports_code_two():
    with serve(error=True, response_delay_ms=400) as portal:
        result = _roundtrip(portal.bus_address, "OpenFile")
    assert result.get("code") == 2
    assert result.get("uris") == []
