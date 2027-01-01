"""Unit tests for source locations and the diagnostic pipeline."""

from __future__ import annotations

import pytest

from omega.core.diagnostics import (
    Diagnostic,
    DiagnosticCollector,
    DiagnosticError,
    Severity,
    SourceLocation,
    default_registry,
    expand_tabs,
)


class TestSourceLocation:
    def test_plain_text_advances_offset_and_column(self) -> None:
        loc = SourceLocation().advance("abc")
        assert (loc.line, loc.column, loc.offset) == (1, 4, 3)

    def test_newline_resets_column_and_increments_line(self) -> None:
        loc = SourceLocation().advance("ab\ncd")
        assert (loc.line, loc.column, loc.offset) == (2, 3, 5)

    def test_tab_advances_to_next_tabstop(self) -> None:
        loc = SourceLocation().advance("a\t")
        assert loc.column == 9
        assert SourceLocation().advance("a\tb").column == 10

    def test_carriage_return_consumed_without_column_change(self) -> None:
        loc = SourceLocation().advance("a\rb")
        assert (loc.column, loc.offset) == (3, 3)

    def test_advance_is_compositional(self) -> None:
        whole = SourceLocation().advance("a\tb\nc")
        staged = SourceLocation().advance("a").advance("\t").advance("b\nc")
        assert whole == staged

    def test_moved_shifts_column_and_offset(self) -> None:
        loc = SourceLocation(line=2, column=3, offset=10).moved(4)
        assert (loc.column, loc.offset, loc.line) == (7, 14, 2)


class TestRendering:
    def test_render_contains_header_and_caret(self) -> None:
        diag = Diagnostic(
            code="OME0001",
            severity=Severity.ERROR,
            message="unexpected token",
            location=SourceLocation(filename="a.om", line=2, column=4),
            excerpt="let x = ?;",
            span=1,
        )
        text = diag.render()
        assert "a.om:2:4: error: [OME0001] unexpected token" in text
        assert "  | let x = ?;" in text
        assert "  |    ^" in text

    def test_caret_aligns_under_tab_expanded_excerpt(self) -> None:
        excerpt = "\tlet x = 1;"
        diag = Diagnostic(
            code="OME0001",
            severity=Severity.ERROR,
            message="bad indentation",
            location=SourceLocation(filename="a.om", line=1, column=9),
            excerpt=excerpt,
            span=1,
        )
        caret_line = diag.render().splitlines()[-1]
        excerpt_prefix = "  | " + expand_tabs(excerpt)
        # The caret must sit exactly under the first character of "let".
        assert caret_line.index("^") == excerpt_prefix.index("let")
        # Its column inside the excerpt equals location.column - 1.
        assert caret_line.index("^") - len("  | ") == 9 - 1


class TestRegistryAndCollector:
    def test_registry_rejects_unknown_code(self) -> None:
        collector = DiagnosticCollector()
        with pytest.raises(KeyError):
            collector.emit("OME9999", "nope")

    def test_duplicate_diagnostics_are_suppressed(self) -> None:
        collector = DiagnosticCollector()
        loc = SourceLocation(filename="a.om")
        first = collector.emit("OME0001", "dup", location=loc)
        second = collector.emit("OME0001", "dup", location=loc)
        assert first is not None and second is None
        assert len(collector.diagnostics) == 1

    def test_fail_fast_raises_on_first_error(self) -> None:
        collector = DiagnosticCollector(fail_fast=True)
        with pytest.raises(DiagnosticError):
            collector.emit("OME0001", "boom")
        assert len(collector.diagnostics) == 1

    def test_error_budget_aborts_with_fatal_diagnostic(self) -> None:
        collector = DiagnosticCollector(max_errors=2)
        with pytest.raises(DiagnosticError) as excinfo:
            for index in range(5):
                collector.emit(
                    "OME0001",
                    f"error {index}",
                    location=SourceLocation(filename="a.om", line=index + 1),
                )
        rendered = excinfo.value.render()
        assert "OME1002" in rendered and "error budget" in rendered

    def test_counts_and_report_summary(self) -> None:
        collector = DiagnosticCollector()
        collector.warning("OME0001", "careful", severity=None)
        collector.note("OME0001", "fyi", severity=None)
        collector.emit("OME0001", "broken")
        counts = collector.counts()
        assert counts[Severity.WARNING] == 1 and counts[Severity.NOTE] == 1
        assert collector.has_errors()
        assert "3 diagnostic(s): 1 error(s), 1 warning(s)" in collector.report()

    def test_report_orders_by_source_position(self) -> None:
        collector = DiagnosticCollector()
        late = SourceLocation(filename="a.om", line=9)
        early = SourceLocation(filename="a.om", line=2)
        collector.emit("OME0001", "late error", location=late)
        collector.emit("OME0001", "early error", location=early)
        body = collector.report().splitlines()
        assert body[0].endswith("early error") and body[1].endswith("late error")

    def test_default_registry_codes_sorted(self) -> None:
        codes = [entry.code for entry in default_registry.codes()]
        assert codes == sorted(codes) and "OME0001" in codes
