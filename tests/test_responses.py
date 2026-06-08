# SPDX-License-Identifier: Apache-2.0
"""Unit tests for the pure Response value type (no D-Bus needed)."""
from __future__ import annotations

import pytest

from filechooser_portal import CANCELLED, ENDED, SUCCESS, Response, path_to_uri


def test_path_to_uri_is_absolute_and_encoded(tmp_path):
    target = tmp_path / "a directory"  # space exercises percent-encoding
    assert path_to_uri(target) == target.as_uri()
    assert path_to_uri(target).startswith("file:///")
    assert "%20" in path_to_uri(target)


def test_path_to_uri_resolves_relative_paths():
    uri = path_to_uri("some-relative-name")
    assert uri.startswith("file:///")
    assert uri.endswith("/some-relative-name")


def test_select_builds_success_with_uris():
    response = Response.select("/opt/ext-a", "/opt/ext-b")
    assert response.code == SUCCESS
    assert response.succeeded
    assert response.uris == ("file:///opt/ext-a", "file:///opt/ext-b")


def test_select_uris_passthrough():
    response = Response.select_uris("file:///already/a/uri")
    assert response.code == SUCCESS
    assert response.uris == ("file:///already/a/uri",)


def test_select_requires_at_least_one_path():
    with pytest.raises(ValueError):
        Response.select()
    with pytest.raises(ValueError):
        Response.select_uris()


def test_cancel_and_error():
    cancelled = Response.cancel()
    assert cancelled.code == CANCELLED
    assert cancelled.uris == ()
    assert not cancelled.succeeded

    errored = Response.error()
    assert errored.code == ENDED
    assert not errored.succeeded


def test_response_is_frozen():
    response = Response.select("/opt/x")
    with pytest.raises(Exception):
        response.code = 1  # type: ignore[misc]
