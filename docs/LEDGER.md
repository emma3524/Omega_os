# OMEGA Development Ledger

Live status document. Updated at the end of every phase. Nothing in this file
may claim execution or testing that did not actually happen.

## Phase plan (agreed)

| Phase | Scope | Status |
|-------|-------|--------|
| 0 | Specification analysis, architecture, interfaces, roadmap | Approved |
| 1 | Foundation: diagnostics, logging, config, property harness, CLI framework | Complete |
| 2 | OMEGA-Lang front end: lexer, AST, recursive-descent parser, semantic analysis, type checking | Not started |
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
  `selfcheck`, `config`; planned commands registered with phases and exit
  code 3.

## Incomplete modules

Everything from Phase 2 onward in the table above.

## Integration status

- CLI loads configuration and applies `log_level` before dispatch (config ↔
  logging integration exercised by tests).
- All future error reporting (compiler, analyser, query parser, verifier)
  must route through `DiagnosticCollector`; the code-range contract is
  documented in `omega/core/diagnostics.py`.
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
  JSON), `config`, environment override through the CLI, `--log-level`
  wiring, clean failure on missing config file, exit code 3 and honest
  stderr for every planned command, usage error path.
- `tests/test_properties.py` — six invariant properties over locations,
  rendering determinism and config round-trips, plus harness behaviour on
  falsification and predicate exceptions.

## Known bugs

- None open in Phase 1 code paths.

Bugs found and fixed by tests during this phase (recorded for traceability):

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

## Outstanding dependencies

- `hypothesis` is unavailable in this environment (package index
  unreachable). Property tests currently run on the in-tree deterministic
  harness; migrate the predicates in `tests/test_properties.py` once
  installable. No runtime dependencies are used or required.
- `pytest` 9.2.0 is installed and is the executed test runner.

## Verification performed

- Command: `python3 -m pytest tests` → **60 passed** (pytest 9.2.0,
  Python 3.13.13), after fixing the three defects listed above.
- Command: `python3 -m omega version` → prints real version/interpreter
  facts; structured dispatch log goes to stderr only.
- Command: `python3 -m omega selfcheck` (and `--json`) → all five checks
  report `ok`; the JSON document is the sole content of stdout.
- Command: `python3 main.py config` → effective merged configuration.
- Command: `python3 main.py run x.om` → exit code 3 with the honest
  "not implemented yet (planned for phase 3)" message on stderr.
- Command: `OMEGA_LOG_LEVEL=error python3 main.py version` → exit 0,
  confirming environment-variable configuration through the CLI.
