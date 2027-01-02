# OMEGA Development Ledger

Live status document. Updated at the end of every phase. Nothing in this file
may claim execution or testing that did not actually happen.

## Phase plan (agreed)

| Phase | Scope | Status |
|-------|-------|--------|
| 0 | Specification analysis, architecture, interfaces, roadmap | Approved |
| 1 | Foundation: diagnostics, logging, config, property harness, CLI framework | Complete |
| 2 | OMEGA-Lang front end: lexer, AST, recursive-descent parser, semantic analysis, type checking | Complete |
| 3 | Bytecode backend + stack VM (frames, GC, tracing, profiling, limits) | Not started |
| 4 | Database engine: storage, B+tree, WAL, transactions, recovery, query language | Not started |
| 5 | OS simulator: PCBs, schedulers, paging, replacement, VFS, IPC, deadlock detection | Not started |
| 6 | Neural engine: tensors, autograd-free backprop, trainers, persistence | Not started |
| 7 | Cryptographic engine: SHA-256, AES, RSA, signatures, HMAC-like MACs, test vectors | Not started |
| 8 | Distributed engine: coordinator/workers, heartbeats, reassignment, replicated metadata | Not started |
| 9 | Static analyser + query optimiser + verification engine | Not started |
| 10 | Self-optimisation pipeline + benchmark suite + documentation closeout | Not started |

Phase numbering above maps to CLI planned-command phases recorded in
`omega/cli.py`.

## OMEGA-Lang summary (phase 2)

Grammar accepted by the parser (the normative copy is the docstring of
`omega/lang/parser.py`):

```
program   := function*
function  := 'func' IDENT ('(' params? ')')? ('->' type)? block
params    := IDENT ':' type (',' IDENT ':' type)*
block     := '{' statement* '}'
statement := 'let' IDENT '=' expr ';'
           | 'var' IDENT (':' type)? '=' expr ';'
           | IDENT '=' expr ';'
           | 'if' expr block ('else' (block | 'if' ...))?
           | 'while' expr block
           | 'return' expr? ';'
           | 'break' ';' | 'continue' ';'
           | block
           | expr ';'
expr      := or-expr with the usual precedence ladder down to literals,
             identifiers, calls and parenthesised exprs.
```

Types: `int`, `string`, `bool`, `unit`. `let` bindings are immutable;
`var` bindings may be reassigned and may carry an annotation. Functions
either declare a return type (every path must `return` a matching value,
checked by `always_returns` over the AST) or return `unit`. `main()` must
exist. Operator typing: arithmetic on `int`, comparisons and equality
yielding `bool`, logical operators on `bool`, unary `-`/`!` on `int`/`bool`
respectively, `%` on `int`.

Diagnostics catalogue (all funnelled through `DiagnosticCollector`, so
rendering, deduplication, budgets and fail-fast behave as in phase 1):

- `OME2001`–`OME2004`: lexer (illegal character, unterminated string,
  invalid escape, malformed numeric literal).
- `OME2101`–`OME2103`: parser (unexpected token, statement cannot start
  with this token, duplicate parameter name).
- `OME3001`–`OME3014`: semantic analysis and typing (undeclared
  identifier, duplicate declaration, assignment to immutable binding,
  type mismatch, non-bool condition, missing return, call arity/argument
  mismatch, operand-type mismatch, unknown annotation, loop-control
  outside a loop, undeclared function, non-function call, unused binding
  as warning, missing `main()`).

## Completed modules (Phase 1)

- `omega/core/diagnostics.py` — severity model, tab-accurate source
  locations, diagnostic rendering with carets, code registry with reserved
  ranges (OME0xxx input, OME1xxx internal, OME2xxx+ reserved per subsystem),
  collector with deduplication, fail-fast mode and error budgets.
- `omega/core/logging.py` — JSON line logging with sorted keys, exception
  serialisation and secret redaction for sensitive keys (`token`, `secret`,
  `password`, `api_key`, `private_key`, `session_key`).
- `omega/core/properties.py` — deterministic seeded property harness used
  until Hypothesis is installable; records seed/trial/payload on failure.
- `omega/config.py` — validated configuration (defaults < JSON file <
  `OMEGA_*` environment), rejecting unknown keys and out-of-range values.
- `omega/cli.py` — registry-driven dispatcher; implemented `version`,
  `selfcheck`, `config`, `compile`; planned commands registered with phases
  and exit code 3.

## Completed modules (Phase 2)

- `omega/lang/tokens.py` — lexer producing a flat token stream with exact
  source locations; whitespace and `#` comments skipped while still
  advancing positions, so the EOF token reports the true input length;
  keyword set, string escapes and numeric literals handled here.
- `omega/lang/syntax.py` — immutable, location-carrying AST for programs,
  functions, parameters and every statement/expression form above. Nodes
  implement `key()` (location-independent structural identity used by tests
  and properties), `render()` (pretty-print back to valid source) and a
  `walk()` iterator; `Program.count_statements()` backs the CLI summary.
- `omega/lang/parser.py` — recursive-descent parser for the grammar above
  with statement-level recovery (skip to the next `;` or block delimiter),
  so a single run reports several syntax errors; always returns a program
  tree plus the recording collector.
- `omega/lang/semantics.py` — two-pass analysis: signatures first (so
  recursion and forward calls resolve), then scoped checking of every
  body. Produces `AnalysisResult` with inferred types for every expression
  (`type_of`, keyed by node identity) for phase 3 bytecode emission, plus
  `FunctionSignature` lookups used for arity/argument checks.
- Front-end integration: `omega/__init__.py` version 0.2.0 phase 2;
  `pyproject.toml` version 0.2.0; the reserved code ranges above registered
  in the shared diagnostics registry.

## Incomplete modules

Everything from Phase 3 onward in the table above.

## Integration status

- CLI loads configuration and applies `log_level` before dispatch (config ↔
  logging integration exercised by tests).
- The OMEGA-Lang front end routes every lexical, syntactic and semantic
  problem through the shared `DiagnosticCollector`; it is the reference
  consumer of the OME2xxx/OME3xxx reserved ranges.
- `compile` consumes the front end and reports a function/statement/typed-
  expression summary; phase 3 (`run`, `inspect`, `vm`, `debug`) will
  consume `AnalysisResult` types for bytecode emission.
- Configuration slots exist for VM limits (`vm_stack_limit`,
  `vm_heap_bytes`, `gc_enabled`), scheduler policy and cluster port; the
  corresponding subsystems do not exist yet.

## Test coverage (actual runs)

- `tests/test_diagnostics.py` — locations (newlines, tabs, CR, composition),
  caret alignment under tab expansion, deduplication, fail-fast, error
  budget abort with OME1002, ordering and summary of reports, registry
  behaviour.
- `tests/test_config.py` — defaults JSON round-trip, rejection of invalid
  values per field, unknown keys, env precedence over file, missing-file and
  malformed-file error paths.
- `tests/test_logging.py` — JSON parseability, extra-field merge, key
  ordering, secret redaction (security test), exception serialisation,
  logger namespacing, handler install/reset.
- `tests/test_cli.py` — real executions of `version`, `selfcheck` (text and
  JSON, six checks), `config`, `compile` (valid source summary, semantic
  error with code and `file:line:col` on stderr and exit 1, syntax error
  exit path, missing argument exit 2, missing file exit 1, warnings-only
  source exiting 0 with the warning on stderr), environment override
  through the CLI, `--log-level` wiring, clean failure on missing config
  file, exit code 3 and honest stderr for every planned command, usage
  error path.
- `tests/test_lang.py` — lexer (token kinds and locations, keywords vs
  identifiers, string escapes, lexical errors OME2001–OME2004), parser
  (statement and expression forms, precedence, `else if` chains, recovery
  emitting OME2101/OME2102/OME2103), AST facilities (`render`/`key`
  round trip, `walk`, `count_statements`), semantics (scoping, immutable
  assignment OME3003, duplicate declarations OME3002, condition typing
  OME3005, call checks OME3007/OME3011/OME3012, operator typing OME3008,
  missing return OME3006, loop-control placement OME3010, unused-binding
  warning OME3013, missing `main` OME3014, `always_returns` cases).
- `tests/test_properties.py` — the phase 1 invariant properties over
  locations, rendering determinism and config round-trips, plus a
  front-end property: randomly generated programs parse, re-render, and
  re-parse to a structurally identical tree (`key()` comparison) with no
  diagnostics.

## Known bugs

- None open in Phase 1 or Phase 2 code paths.

Bugs found and fixed by tests during Phase 1 (recorded for traceability):

- `configure_logging(force=True)` called `Logger.close()`, which does not
  exist; replaced with handler removal only.
- `DiagnosticCollector` clamped `max_errors` to a floor of 20, so tight
  error budgets could never abort; the floor is now 1.
- The error-budget abort path re-entered itself because the OME1002
  overflow diagnostic also counted as an error; the overflow diagnostic is
  now appended directly instead of being emitted.

## Technical debt and limitations

- Property harness performs no shrinking; Hypothesis remains preferred.
- `SourceLocation.advance` treats `\r` as offset-only (documented rule);
  the flat-text tab property therefore excludes `\r` by design.
- The type checker is monomorphic: no generics, no overloads, and every
  expression node keeps its inferred type in a dict keyed by `id(node)`,
  which the AST must therefore keep alive until phase 3 consumes it.
- Parser recovery is statement-level only; malformed declarations can
  suppress subsequent errors inside the same statement.

## Outstanding dependencies

- `hypothesis` is unavailable in this environment (package index
  unreachable). Property tests currently run on the in-tree deterministic
  harness; migrate the predicates in `tests/test_properties.py` once
  installable. No runtime dependencies are used or required.
- `pytest` 9.2.0 is installed and is the executed test runner.

## Verification performed (Phase 2 closeout)

- Command: `python3 -m pytest tests` → **110 passed** (pytest 9.2.0,
  Python 3.13.13): 19 front-end tests in `tests/test_lang.py`, the
  expanded CLI tests including the `compile` command, and the added
  render-round-trip property alongside the phase 1 suite.
- Command: `python3 -m omega selfcheck` (and `--json`) → all six checks
  report `ok`, including `frontend` ("front end parses and type-checks the
  sample program"); the JSON document is the sole content of stdout.
- Command: `python3 -m omega compile .scratch/good.om` → exit 0 with the
  one-line front-end summary on stdout (2 functions, statements and typed
  expressions counted).
- Command: `python3 -m omega compile .scratch/bad.om` → exit 1 with nine
  rendered diagnostics on stderr covering OME3003, OME3002, OME3005,
  OME3010, OME3004, OME3011, OME3013 and OME3006, each with
  `file:line:column` and a source excerpt with a caret.
- Command: `python3 -m omega compile .scratch/lex.om` → exit 1 with
  OME2001 rendered under the offending `@` character at column 24.
- Command: `python3 -m omega run x.om` → exit code 3 with the honest
  "not implemented yet (planned for phase 3)" message on stderr.

Phase 1 verification (unchanged, still passing as part of the 110-test
run): `version`, `config` real executions, environment override through
`OMEGA_LOG_LEVEL`, structured dispatch logging on stderr only.
