"""Shared foundation primitives used by every OMEGA subsystem."""

from omega.core.diagnostics import (
    CodeRegistry,
    Diagnostic,
    DiagnosticCollector,
    DiagnosticError,
    Severity,
    SourceLocation,
    default_registry,
)
from omega.core.properties import PropertyReport, check_property

__all__ = [
    "CodeRegistry",
    "Diagnostic",
    "DiagnosticCollector",
    "DiagnosticError",
    "PropertyReport",
    "Severity",
    "SourceLocation",
    "check_property",
    "default_registry",
]
