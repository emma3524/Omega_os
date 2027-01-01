"""OMEGA: an integrated computing environment written entirely in Python.

Phase 1 delivers the shared foundation layer: diagnostics, structured
logging, configuration, a deterministic property-testing harness, and the
command-line dispatch framework. Subsequent phases build the language
compiler, virtual machine, database engine, operating-system simulator,
neural engine, cryptographic engine, distributed engine, static analyser,
query optimiser, verification engine and the self-optimisation pipeline on
top of these primitives.
"""

from __future__ import annotations

VERSION: str = "0.1.0"
PHASE: int = 1

__all__ = ["PHASE", "VERSION"]
