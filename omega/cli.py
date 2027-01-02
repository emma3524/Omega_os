

from __future__ import annotations

import argparse
import json
import platform
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import omega
from omega.config import ConfigError, OmegaConfig
from omega.core.diagnostics import (
    Diagnostic,
    DiagnosticCollector,
    DiagnosticError,
    Severity,
    SourceLocation,
)
from omega.core.logging import configure_logging, get_logger, reset_logging
from omega.core.properties import check_property
from omega.lang import analyse, parse
from omega.lang.syntax import BinaryExpr, walk

Handler = Callable[[argparse.Namespace], int]
ExitCode = int


@dataclass(frozen=True, slots=True)
class CommandSpec:

    name: str
    help_text: str
    phase: int
    handler: Handler | None


_COMMANDS: dict[str, CommandSpec] = {}
_LOG = get_logger("cli")


def command(name: str, help_text: str, phase: int) -> Callable[[Handler], Handler]:
    """Register an implemented command handler."""

    def register(handler: Handler) -> Handler:
        _COMMANDS[name] = CommandSpec(name, help_text, phase, handler)
        return handler

    return register


def planned(name: str, help_text: str, phase: int) -> None:
    """Register a command that a later phase will implement."""
    _COMMANDS[name] = CommandSpec(name, help_text, phase, None)


@command("version", "Print OMEGA version and interpreter information.", 1)
def cmd_version(args: argparse.Namespace) -> int:
    print(f"omega {omega.VERSION} (phase {omega.PHASE})")
    print(f"python {platform.python_version()} on {platform.system().lower()}")
    return 0


def _selfcheck_checks(seed: int) -> list[tuple[str, Callable[[], str]]]:
    def check_version() -> str:
        return f"version constant is {omega.VERSION}"

    def check_diagnostics() -> str:
        diagnostic = Diagnostic(
            code="OME0001",
            severity=Severity.ERROR,
            message="selfcheck sample",
            location=SourceLocation(filename="sample.om", line=3, column=5),
            excerpt="let x = :",
            span=1,
        )
        rendered = diagnostic.render()
        assert "^" in rendered and "sample.om:3:5" in rendered
        return "diagnostic rendering includes location and caret"

    def check_collector() -> str:
        collector = DiagnosticCollector(max_errors=2, fail_fast=False)
        location = SourceLocation(filename="sample.om")
        collector.emit("OME0001", "first", location=location)
        collector.emit("OME0001", "first", location=location)
        assert len(collector.diagnostics) == 1
        assert collector.has_errors()
        return "collector deduplicates identical diagnostics"

    def check_config() -> str:
        config = OmegaConfig()
        assert OmegaConfig.from_mapping(json.loads(config.to_json())) == config
        return "configuration round-trips through JSON"

    def check_properties(seed_value: int = seed) -> str:
        report = check_property(
            "selfcheck.advance-consistency",
            lambda rng: "".join(rng.choice("ab\t\n") for _ in range(rng.randint(0, 24))),
            lambda text: SourceLocation().advance(text).offset == len(text),
            trials=10,
            seed=seed_value,
        )
        if not report.passed:
            raise AssertionError(report.render())
        return f"property harness passes (seed {report.seed})"

    def check_frontend() -> str:
        source = (
            "func main() {\n"
            "    let answer = 6 * 7;\n"
            "    var report: string = \"ok\";\n"
            "    if answer > 40 {\n"
            "        report = \"big\";\n"
            "    }\n"
            "}\n"
        )
        collector = DiagnosticCollector()
        result = parse(source, filename="selfcheck.om", collector=collector)
        analysis, _ = analyse(result.program, collector)
        assert not collector.has_errors(), collector.report()
        assert analysis.type_of(
            next(node for node in walk(result.program) if isinstance(node, BinaryExpr))
        ).name == "int"
        return "front end parses and type-checks the sample program"

    return [
        ("version", check_version),
        ("diagnostics", check_diagnostics),
        ("collector", check_collector),
        ("config", check_config),
        ("properties", lambda: check_properties()),
        ("frontend", check_frontend),
    ]


@command("selfcheck", "Run built-in sanity checks of the foundation and front end.", 1)
def cmd_selfcheck(args: argparse.Namespace) -> int:
    results: list[dict[str, str]] = []
    all_ok = True
    for name, check in _selfcheck_checks(args.seed):
        try:
            detail = check()
            results.append({"check": name, "status": "ok", "detail": detail})
        except Exception as exc:  # noqa: BLE001
            all_ok = False
            results.append(
                {"check": name, "status": "failed", "detail": f"{type(exc).__name__}: {exc}"}
            )
    if args.json:
        print(json.dumps({"status": "ok" if all_ok else "failed", "results": results}))
    else:
        for entry in results:
            marker = "ok" if entry["status"] == "ok" else "FAIL"
            print(f"[{marker}] {entry['check']}: {entry['detail']}")
    return 0 if all_ok else 1


@command("config", "Print the effective configuration (file and environment merged).", 1)
def cmd_config(args: argparse.Namespace) -> int:
    config = _load_config(args)
    print(config.to_json())
    return 0


@command(
    "compile",
    "Run the OMEGA-Lang front end (lexing, parsing, semantic analysis) on a source file.",
    2,
)
def cmd_compile(args: argparse.Namespace) -> int:
    if args.source is None:
        print("omega: compile requires a source file", file=sys.stderr)
        return 2
    path = Path(args.source)
    source = path.read_text(encoding="utf-8")
    collector = DiagnosticCollector()
    result = parse(source, filename=str(path), collector=collector)
    analysis, _ = analyse(result.program, collector)
    if collector.has_errors():
        print(collector.report(), file=sys.stderr)
        return 1
    if collector.diagnostics:
        print(collector.report(), file=sys.stderr)
    print(
        f"{path}: front end ok ({len(result.program.functions)} function(s), "
        f"{result.program.count_statements()} statement(s), "
        f"{len(analysis.expression_types)} typed expression(s))"
    )
    return 0


planned("run", "Compile and execute an OMEGA-Lang source file on the OMEGA VM.", 3)
planned("debug", "Run a program under execution tracing.", 3)
planned("inspect", "Disassemble bytecode with source mappings.", 3)
planned("database", "Interact with the embedded database engine (shell, recover).", 4)
planned("vm", "Inspect VM status and memory (status, memory).", 3)
planned("os", "Run the operating-system simulator.", 5)
planned("cluster", "Start and inspect the distributed execution engine.", 7)
planned("analyse", "Run the static analyser over Python or OMEGA-Lang source.", 6)
planned("optimise", "Run the experimental self-optimisation pipeline.", 8)
planned("verify", "Check supported correctness properties of a program.", 9)
planned("benchmark", "Run the OMEGA benchmark suite.", 10)


def _load_config(args: argparse.Namespace) -> OmegaConfig:
    return OmegaConfig.load(getattr(args, "config", None))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="omega",
        description="OMEGA: an integrated Python-only computing environment.",
    )
    parser.add_argument("--config", default=None, help="Path to omega.json (default: ./omega.json).")
    parser.add_argument("--log-level", default=None, help="debug|info|warning|error (default: config).")
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    for spec in _COMMANDS.values():
        sub = subparsers.add_parser(spec.name, help=f"{spec.help_text} [phase {spec.phase}]")
        if spec.name == "selfcheck":
            sub.add_argument("--json", action="store_true", help="Emit machine-readable output.")
            sub.add_argument("--seed", type=int, default=0, help="Seed for deterministic checks.")
        if spec.name in {"compile", "run", "debug", "inspect", "analyse", "optimise", "verify"}:
            sub.add_argument("source", nargs="?", help="Source file to operate on.")
        if spec.name == "database":
            sub.add_argument("action", nargs="?", choices=["shell", "recover"], help="Subcommand.")
        if spec.name == "vm":
            sub.add_argument("action", nargs="?", choices=["status", "memory"], help="Subcommand.")
        if spec.name == "cluster":
            sub.add_argument("action", nargs="?", choices=["start", "status"], help="Subcommand.")
        if spec.name == "os":
            sub.add_argument("action", nargs="?", choices=["simulate"], help="Subcommand.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, apply configuration, dispatch. Returns an exit code."""
    argv = list(sys.argv[1:]) if argv is None else argv
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help(sys.stderr)
        return 2
    spec = _COMMANDS[args.command]
    try:
        config = _load_config(args)
        level = args.log_level or config.log_level
        configure_logging(level)
        _LOG.info("dispatching command", extra={"command": spec.name, "phase": spec.phase})
        if spec.handler is None:
            print(
                f"omega: command {spec.name!r} is not implemented yet "
                f"(planned for phase {spec.phase}); see docs/LEDGER.md",
                file=sys.stderr,
            )
            return 3
        code: int = spec.handler(args)
        reset_logging()
        return code
    except (ConfigError, DiagnosticError, OSError) as exc:
        print(f"omega: {exc}", file=sys.stderr)
        return 1
