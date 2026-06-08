# SPDX-License-Identifier: Apache-2.0
"""Allow ``python -m filechooser_portal`` to run the CLI."""
from __future__ import annotations

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
