#!/usr/bin/env python3
"""Convenience entry point for the OMEGA CLI (equivalent to ``omega ...``)."""

from __future__ import annotations

import sys

from omega.cli import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
