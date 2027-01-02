# OMEGA

An integrated computing environment written entirely in Python 3.13:
a custom language and compiler, a bytecode virtual machine, an embedded
database engine, an operating-system simulator, a from-scratch neural
network engine, educational cryptography, a distributed task engine, a
static analyser, a query optimiser, a logic verification engine, and an
experimental self-optimisation pipeline, all sharing one foundation layer.

Status: **Phase 2 (OMEGA-Lang front end) complete.** See `docs/LEDGER.md`
for the phase plan, language summary, real test coverage, known debt and
outstanding dependencies.

## Layout

```
omega/            core Python package
  core/           diagnostics, structured logging, property harness
  lang/           OMEGA-Lang lexer, AST, parser, semantic analysis
  config.py       validated runtime configuration
  cli.py          registry-driven command-line interface
main.py           CLI entry point (python3 main.py <command>)
omega_cli.py      secondary CLI entry point
tests/            unit, integration, security and property tests
docs/LEDGER.md    development ledger (source of truth for status)
```

## Commands

Implemented (real operations):

```
python3 main.py version      # version and interpreter facts
python3 main.py selfcheck    # sanity checks of foundation and front end (--json available)
python3 main.py config       # effective configuration after file + environment merge
python3 main.py compile x.om # lex, parse and type-check an OMEGA-Lang source file
```

`compile` prints a front-end summary on stdout, renders all diagnostics
(with carets and source locations) on stderr, and exits 0 (ok, warnings
allowed), 1 (lexical, syntax or semantic errors; missing file) or 2
(missing source argument).

Registered but not implemented yet; they exit with code 3 and say so
explicitly, listing their planned phase:

`run debug inspect vm analyse database os cluster optimise verify benchmark`

## OMEGA-Lang (phase 2)

A small statically typed language: functions with typed parameters and
return types, `let` (immutable) and `var` (mutable) bindings, `if`/`else`,
`while`, `return`, `break`, `continue`; integer, string and bool literals;
arithmetic, comparison, logical and unary operators; and calls. Types are
`int`, `string`, `bool` and `unit`. The grammar, operator precedence and
the diagnostics catalogue live in `docs/LEDGER.md` and the module
docstrings under `omega/lang/`.

## Configuration

Defaults may be overridden by `omega.json` and then `OMEGA_*` environment
variables, e.g. `OMEGA_LOG_LEVEL=debug`, `OMEGA_VM_STACK_LIMIT=4096`,
`OMEGA_SCHEDULER_POLICY=sjf`, `OMEGA_GC_ENABLED=off`. Unknown keys and
invalid values are rejected with field-level errors.

## Testing

```
python3 -m pytest tests       # full suite (pytest 9.2.0, Python 3.13)
python3 -m omega selfcheck    # dependency-free sanity run
```

Property tests run on a deterministic in-tree harness because Hypothesis is
not installable in this environment; predicates are written to migrate to
Hypothesis unchanged.
