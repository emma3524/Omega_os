#!/usr/bin/env python3
"""Secondary CLI entry point (kept for the layout in the project brief)."""

from __future__ import annotations

import sys

from omega.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
