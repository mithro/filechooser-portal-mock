# SPDX-License-Identifier: Apache-2.0
"""Response values for the mock FileChooser portal.

A :class:`Response` describes what the portal hands back to an application when
it opens a file dialog: a success carrying one or more selected paths, a user
cancellation, or an error. This module has no GLib/D-Bus imports so responses
can be constructed and unit-tested without a desktop stack.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

# Portal response codes, as defined for the org.freedesktop.portal.Request
# "Response" signal.
SUCCESS = 0
CANCELLED = 1
ENDED = 2  # the request ended some other way; treated as a failure

__all__ = ["SUCCESS", "CANCELLED", "ENDED", "Response", "path_to_uri"]


def path_to_uri(path) -> str:
    """Return an absolute, percent-encoded ``file://`` URI for *path*.

    Relative paths are resolved against the current working directory, matching
    what a real file chooser returns.
    """
    return Path(os.path.abspath(os.fspath(path))).as_uri()


@dataclass(frozen=True)
class Response:
    """A portal answer: a response *code* plus optional selected *uris*.

    Prefer the constructors over building instances directly::

        Response.select("/path/to/extension")   # success, one path
        Response.select(path_a, path_b)          # success, multiple paths
        Response.cancel()                        # user cancelled
        Response.error()                         # request failed

    *extra* may hold additional portal result keys; when used with the live
    portal its values must already be ``GLib.Variant`` instances (anything else
    is skipped with a warning).
    """

    code: int = SUCCESS
    uris: tuple = ()
    extra: Mapping = field(default_factory=dict)

    @classmethod
    def select(cls, *paths, **extra) -> "Response":
        """Success response selecting one or more filesystem *paths*."""
        if not paths:
            raise ValueError("Response.select() requires at least one path")
        return cls(code=SUCCESS,
                   uris=tuple(path_to_uri(p) for p in paths),
                   extra=extra)

    @classmethod
    def select_uris(cls, *uris, **extra) -> "Response":
        """Success response selecting one or more pre-formed *uris*."""
        if not uris:
            raise ValueError("Response.select_uris() requires at least one URI")
        return cls(code=SUCCESS, uris=tuple(uris), extra=extra)

    @classmethod
    def cancel(cls) -> "Response":
        """Response indicating the user cancelled the dialog."""
        return cls(code=CANCELLED)

    @classmethod
    def error(cls) -> "Response":
        """Response indicating the request failed."""
        return cls(code=ENDED)

    @property
    def succeeded(self) -> bool:
        return self.code == SUCCESS
