"""Source locations and structured diagnostics.

Every subsystem that reports problems (compiler front end, semantic
analyser, static analyser, query parser, verification engine) funnels its
findings through this module so that message layout, severity handling and
error budgets behave identically everywhere.

Diagnostic code ranges
---------------------
- ``OME0xxx``  input and I/O problems (unreadable sources, bad encodings)
- ``OME1xxx``  internal invariant violations (bugs in OMEGA itself)
- ``OME2xxx``  reserved for OMEGA-Lang lexer and parser diagnostics
- ``OME3xxx``  reserved for OMEGA-Lang semantic-analysis diagnostics
- ``OME4xxx``  reserved for the static analyser
- ``OME5xxx``  reserved for the database query language
- ``OME6xxx``  reserved for the verification engine
- ``OME7xxx``  reserved for the distributed engine protocol
- ``OME8xxx``  reserved for the self-optimisation pipeline

Column semantics
----------------
Columns are 1-based character positions. A tab advances the column to the
next multiple of :data:`TABSTOP` (matching how terminals render tabs), so a
caret rendered under an expanded excerpt lines up with the offending
character. ``\\r`` is consumed for offset accounting but never changes the
column; newlines reset the column to 1.
"""

from __future__ import annotations

import enum
from collections.abc import Iterable
from dataclasses import dataclass, field

TABSTOP: int = 8


class Severity(enum.IntEnum):
    """Severity of a diagnostic, ordered from least to most serious."""

    NOTE = 10
    WARNING = 20
    ERROR = 30
    FATAL = 40

    @property
    def label(self) -> str:
        return {
            Severity.NOTE: "note",
            Severity.WARNING: "warning",
            Severity.ERROR: "error",
            Severity.FATAL: "fatal",
        }[self]

    @classmethod
    def parse(cls, text: str) -> "Severity":
        try:
            return cls[text.upper()]
        except KeyError as exc:  # pragma: no cover - defensive
            raise ValueError(f"unknown severity {text!r}") from exc


@dataclass(frozen=True, slots=True)
class SourceLocation:
    """A position inside a source (or query) text.

    ``offset`` is the 0-based character offset, ``line``/``column`` are
    1-based human coordinates.
    """

    filename: str = "<input>"
    line: int = 1
    column: int = 1
    offset: int = 0

    def advance(self, text: str) -> "SourceLocation":
        """Return the location reached after consuming ``text``.

        Tab handling matches :func:`expand_tabs` so that rendered carets
        stay aligned with the expanded excerpt.
        """
        line, column, offset = self.line, self.column, self.offset
        for char in text:
            offset += 1
            if char == "\n":
                line += 1
                column = 1
            elif char == "\t":
                column += TABSTOP - ((column - 1) % TABSTOP)
            # '\r' and ordinary characters do not change the column rules
            # beyond the default "next character" position.
            elif char != "\r":
                column += 1
        return SourceLocation(self.filename, line, column, offset)

    def moved(self, chars: int) -> "SourceLocation":
        """Advance by ``chars`` ordinary (non-newline, non-tab) characters."""
        return SourceLocation(
            self.filename, self.line, self.column + chars, self.offset + chars
        )


def expand_tabs(text: str, tabstop: int = TABSTOP) -> str:
    """Expand tabs the same way :meth:`SourceLocation.advance` counts them."""
    out: list[str] = []
    for char in text:
        if char == "\t":
            out.append(" " * (tabstop - (len("".join(out)) % tabstop)))
        else:
            out.append(char)
    return "".join(out)


@dataclass(frozen=True, slots=True)
class DiagnosticCode:
    """A registered diagnostic code with its default severity."""

    code: str
    severity: Severity
    description: str


class CodeRegistry:
    """Registry mapping diagnostic codes to default severities."""

    def __init__(self) -> None:
        self._codes: dict[str, DiagnosticCode] = {}

    def register(self, code: str, severity: Severity, description: str) -> DiagnosticCode:
        if code in self._codes:
            raise ValueError(f"diagnostic code {code} already registered")
        entry = DiagnosticCode(code, severity, description)
        self._codes[code] = entry
        return entry

    def require(self, code: str) -> DiagnosticCode:
        try:
            return self._codes[code]
        except KeyError as exc:
            raise KeyError(f"unregistered diagnostic code {code!r}") from exc

    def __contains__(self, code: str) -> bool:
        return code in self._codes

    def codes(self) -> tuple[DiagnosticCode, ...]:
        return tuple(sorted(self._codes.values(), key=lambda entry: entry.code))


def _build_default_registry() -> CodeRegistry:
    registry = CodeRegistry()
    registry.register("OME0001", Severity.ERROR, "malformed or unreadable input")
    registry.register(
        "OME1001", Severity.FATAL, "internal invariant violated in OMEGA itself"
    )
    registry.register(
        "OME1002", Severity.FATAL, "too many errors emitted; compilation aborted"
    )
    # OMEGA-Lang lexer (OME2xxx front-end range, lexical half)
    registry.register("OME2001", Severity.ERROR, "illegal character in source input")
    registry.register("OME2002", Severity.ERROR, "unterminated string literal")
    registry.register("OME2003", Severity.ERROR, "invalid escape sequence in string literal")
    registry.register("OME2004", Severity.ERROR, "malformed numeric literal")
    # OMEGA-Lang parser (OME2xxx front-end range, syntactic half)
    registry.register("OME2101", Severity.ERROR, "unexpected token during parsing")
    registry.register("OME2102", Severity.ERROR, "statement cannot start with this token")
    registry.register("OME2103", Severity.ERROR, "duplicate parameter name in one signature")
    # OMEGA-Lang semantic analysis and type checking (OME3xxx range)
    registry.register("OME3001", Severity.ERROR, "use of an undeclared identifier")
    registry.register("OME3002", Severity.ERROR, "duplicate declaration in the same scope")
    registry.register("OME3003", Severity.ERROR, "assignment to an immutable binding")
    registry.register("OME3004", Severity.ERROR, "type mismatch")
    registry.register("OME3005", Severity.ERROR, "condition is not of type bool")
    registry.register("OME3006", Severity.ERROR, "function may finish without returning a value")
    registry.register("OME3007", Severity.ERROR, "call arity or argument-type mismatch")
    registry.register("OME3008", Severity.ERROR, "operator applied to operands of wrong type")
    registry.register("OME3009", Severity.ERROR, "unknown type name in annotation")
    registry.register("OME3010", Severity.ERROR, "break or continue outside of a loop")
    registry.register("OME3011", Severity.ERROR, "call to an undeclared function")
    registry.register("OME3012", Severity.ERROR, "calling a value that is not a function")
    registry.register("OME3013", Severity.WARNING, "declared binding is never used")
    registry.register("OME3014", Severity.ERROR, "program lacks a main() entry point")
    return registry


default_registry: CodeRegistry = _build_default_registry()


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """A single structured finding tied to a source location."""

    code: str
    severity: Severity
    message: str
    location: SourceLocation = field(default_factory=SourceLocation)
    excerpt: str | None = None
    span: int = 1

    def render(self) -> str:
        """Render the diagnostic with a caret pointing at the span."""
        loc = self.location
        header = (
            f"{loc.filename}:{loc.line}:{loc.column}: "
            f"{self.severity.label}: [{self.code}] {self.message}"
        )
        lines = [header]
        if self.excerpt is not None:
            expanded = expand_tabs(self.excerpt)
            caret_pad = max(self.location.column - 1, 0)
            if caret_pad > len(expanded):
                caret_pad = len(expanded)
            span = max(self.span, 1)
            lines.append(f"  | {expanded}")
            lines.append(f"  | {' ' * caret_pad}{'^' * span}")
        return "\n".join(lines)

    def key(self) -> tuple[str, int, str, str, int, int]:
        """Stable identity used for duplicate suppression."""
        loc = self.location
        return (self.code, self.severity, self.message, loc.filename, loc.line, loc.column)


class DiagnosticError(Exception):
    """Raised when diagnostics warrant aborting the current operation."""

    def __init__(self, diagnostics: Iterable[Diagnostic], summary: str) -> None:
        self.diagnostics: tuple[Diagnostic, ...] = tuple(diagnostics)
        self.summary = summary
        super().__init__(self.render())

    def render(self) -> str:
        rendered = "\n".join(diag.render() for diag in self.diagnostics)
        return f"{self.summary}\n{rendered}" if rendered else self.summary


class DiagnosticCollector:
    """Accumulates diagnostics with deduplication and an error budget.

    ``fail_fast`` aborts on the first error; otherwise the collector aborts
    once ``max_errors`` errors have been emitted, mirroring the behaviour of
    production compilers that stop rather than flood the user.
    """

    def __init__(
        self,
        *,
        registry: CodeRegistry | None = None,
        max_errors: int = 20,
        fail_fast: bool = False,
    ) -> None:
        self._registry = registry if registry is not None else default_registry
        self._diagnostics: list[Diagnostic] = []
        self._seen: set[tuple[str, int, str, str, int, int]] = set()
        self._max_errors = max(1, max_errors)
        self._fail_fast = fail_fast

    @property
    def diagnostics(self) -> tuple[Diagnostic, ...]:
        return tuple(self._diagnostics)

    @property
    def max_errors(self) -> int:
        return self._max_errors

    def emit(
        self,
        code: str,
        message: str,
        *,
        location: SourceLocation | None = None,
        excerpt: str | None = None,
        span: int = 1,
        severity: Severity | None = None,
    ) -> Diagnostic | None:
        """Record a diagnostic; returns ``None`` when it was a duplicate."""
        if code not in self._registry:
            raise KeyError(f"unregistered diagnostic code {code!r}")
        effective = severity if severity is not None else self._registry.require(code).severity
        diagnostic = Diagnostic(
            code=code,
            severity=effective,
            message=message,
            location=location if location is not None else SourceLocation(),
            excerpt=excerpt,
            span=span,
        )
        key = diagnostic.key()
        if key in self._seen:
            return None
        self._seen.add(key)
        self._diagnostics.append(diagnostic)
        if effective >= Severity.ERROR:
            self._maybe_abort()
        return diagnostic

    def note(self, code: str, message: str, **kwargs: object) -> Diagnostic | None:
        kwargs.pop("severity", None)
        return self.emit(code, message, severity=Severity.NOTE, **kwargs)  # type: ignore[arg-type]

    def warning(self, code: str, message: str, **kwargs: object) -> Diagnostic | None:
        kwargs.pop("severity", None)
        return self.emit(code, message, severity=Severity.WARNING, **kwargs)  # type: ignore[arg-type]

    def fatal(self, code: str, message: str, **kwargs: object) -> Diagnostic | None:
        kwargs.pop("severity", None)
        return self.emit(code, message, severity=Severity.FATAL, **kwargs)  # type: ignore[arg-type]

    def counts(self) -> dict[Severity, int]:
        counts = {severity: 0 for severity in Severity}
        for diagnostic in self._diagnostics:
            counts[diagnostic.severity] += 1
        return counts

    def has_errors(self) -> bool:
        return any(d.severity >= Severity.ERROR for d in self._diagnostics)

    def report(self) -> str:
        """Render every diagnostic, ordered by source position, plus a summary."""
        ordered = sorted(
            self._diagnostics,
            key=lambda d: (d.location.filename, d.location.line, d.location.column, d.code),
        )
        body = "\n".join(diag.render() for diag in ordered)
        errors = self.counts()[Severity.ERROR] + self.counts()[Severity.FATAL]
        warnings = self.counts()[Severity.WARNING]
        summary = f"{len(ordered)} diagnostic(s): {errors} error(s), {warnings} warning(s)"
        return f"{body}\n{summary}" if body else summary

    def _maybe_abort(self) -> None:
        errors = sum(
            1 for d in self._diagnostics if d.severity >= Severity.ERROR
        )
        if self._fail_fast and errors >= 1:
            raise DiagnosticError(self._diagnostics, "aborting: first error encountered")
        if errors > self._max_errors:
            # Built directly (not via emit) so the overflow diagnostic cannot
            # re-enter the budget check and recurse.
            overflow = Diagnostic(
                code="OME1002",
                severity=Severity.FATAL,
                message=f"error budget of {self._max_errors} exceeded; stopping",
            )
            self._diagnostics.append(overflow)
            self._seen.add(overflow.key())
            raise DiagnosticError(
                [*self._diagnostics],
                f"aborting: more than {self._max_errors} errors",
            )
