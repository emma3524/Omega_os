"""Property-based tests executed with the deterministic in-tree harness.

These properties are written so they can be moved onto Hypothesis with the
same predicates once the dependency is available (see docs/LEDGER.md).
"""

from __future__ import annotations

import json
import random
import string

from omega.config import OmegaConfig
from omega.core.diagnostics import Diagnostic, Severity, SourceLocation, expand_tabs
from omega.core.properties import check_property
from omega.lang import parse

_TEXT_ALPHABET = "ab\t\n c{}()="
_FLAT_ALPHABET = "ab\tc d=()"


def _random_text(rng: random.Random) -> str:
    length = rng.randint(0, 32)
    return "".join(rng.choice(_TEXT_ALPHABET) for _ in range(length))


def _random_flat_text(rng: random.Random) -> str:
    length = rng.randint(0, 32)
    return "".join(rng.choice(_FLAT_ALPHABET) for _ in range(length))


def _random_identifier(rng: random.Random) -> str:
    length = rng.randint(1, 12)
    return "".join(rng.choice(string.ascii_letters + "_") for _ in range(length))


def _advance_one_by_one(location: SourceLocation, text: str) -> SourceLocation:
    current = location
    for char in text:
        current = current.advance(char)
    return current


def _round_trip_program() -> bool:
    rng = random.Random(4242)
    operators = ["+", "-", "*", "%", "<", "==", "and", "or"]

    def expression(depth: int) -> str:
        if depth == 0 or rng.random() < 0.25:
            return rng.choice(["1", "2", "40", "true", '"s"'])
        left, right = expression(depth - 1), expression(depth - 1)
        return f"({left} {rng.choice(operators)} {right})"

    source = (
        f"func f(n: int) -> int {{ return {expression(3)}; }}\n"
        f"func main() {{ let x = f({expression(2)}); x; }}\n"
    )
    first = parse(source)
    second = parse(first.program.render())
    return (
        not first.collector.has_errors()
        and not second.collector.has_errors()
        and first.program.key() == second.program.key()
    )


PROPERTIES = [
    (
        "advance.chunk-equals-incremental",
        _random_text,
        lambda text: SourceLocation().advance(text)
        == _advance_one_by_one(SourceLocation(), text),
    ),
    (
        "advance.offset-equals-length",
        _random_text,
        lambda text: SourceLocation().advance(text).offset == len(text),
    ),
    (
        "advance.lines-equals-newline-count-plus-one",
        _random_text,
        lambda text: SourceLocation().advance(text).line == 1 + text.count("\n"),
    ),
    (
        # Single-line text: the tab-expanded excerpt length equals the column
        # the scanner reports, which is exactly what keeps carets aligned.
        "tabs.expand-width-matches-column-math",
        _random_flat_text,
        lambda text: len(expand_tabs(text)) == SourceLocation().advance(text).column - 1,
    ),
    (
        "diagnostic.render-is-deterministic",
        _random_identifier,
        lambda name: Diagnostic(
            code="OME0001",
            severity=Severity.ERROR,
            message=f"problem in {name}",
            location=SourceLocation(filename=f"{name}.om", line=2, column=3),
        ).render()
        == Diagnostic(
            code="OME0001",
            severity=Severity.ERROR,
            message=f"problem in {name}",
            location=SourceLocation(filename=f"{name}.om", line=2, column=3),
        ).render(),
    ),
    (
        "config.defaults-round-trip-stably",
        _random_identifier,
        lambda _name: OmegaConfig().to_json()
        == OmegaConfig.from_mapping(json.loads(OmegaConfig().to_json())).to_json(),
    ),
    (
        "frontend.render-round-trip-preserves-structure",
        _random_identifier,
        lambda _name: _round_trip_program(),
    ),
]


class TestPropertySuite:
    def test_all_properties_hold(self) -> None:
        failures = []
        for name, generate, predicate in PROPERTIES:
            report = check_property(name, generate, predicate, trials=40, seed=20240101)
            if not report.passed:
                failures.append(report.render())
        assert not failures, "\n".join(failures)

    def test_harness_reports_first_failure_with_reproduction(self) -> None:
        report = check_property(
            "always-fails",
            _random_text,
            lambda text: False,
            trials=5,
            seed=99,
        )
        assert not report.passed
        assert report.failures[0].trial == 0
        assert "seed" in report.render() and "falsified" in report.render()

    def test_harness_captures_predicate_exceptions(self) -> None:
        def explode(text: object) -> bool:
            raise RuntimeError("predicate exploded")

        report = check_property("predicate-raises", _random_text, explode, trials=3, seed=1)
        assert not report.passed
        assert "RuntimeError" in report.render()
