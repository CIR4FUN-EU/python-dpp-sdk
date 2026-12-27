"""Entry point for ``python -m dpp_sdk``; see dpp_sdk._cli."""

from __future__ import annotations

import sys

from ._cli import main

raise SystemExit(main(sys.argv[1:]))
