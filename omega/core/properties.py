"""A deterministic, seeded property-testing harness.

Hypothesis is the preferred property-testing tool and is listed as a dev
dependency, but the build environment for OMEGA may be offline. This module
provides a dependency-free fallback with reproducible runs: every check
derives its generator from a stable seed plus the property name, records the
seed, trial index and offending payload when it fails, and reports success
otherwise. It deliberately performs no shrinking; failing payloads are small
because the generators used with it emit small inputs.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

Generator = Callable[[random.Random], object]
Predicate = Callable[[object], bool]


@dataclass(frozen=True, slots=True)
class PropertyFailure:
    """A single failing trial with reproduction data."""

    trial: int
    seed: int
    payload: str

    def render(self) -> str:
        return (
            f"falsified at trial {self.trial} (seed {self.seed}) "
            f"with payload {self.payload}"
        )


@dataclass(frozen=True, slots=True)
class PropertyReport:
    """Outcome of a property run."""

    name: str
    trials: int
    seed: int
    failures: tuple[PropertyFailure, ...]

    @property
    def passed(self) -> bool:
        return not self.failures

    def render(self) -> str:
        status = "passed" if self.passed else "FAILED"
        head = f"property {self.name!r}: {status} over {self.trials} trial(s) (seed {self.seed})"
        details = [failure.render() for failure in self.failures]
        return "\n".join([head, *details])


def check_property(
    name: str,
    generate: Generator,
    predicate: Predicate,
    *,
    trials: int = 50,
    seed: int = 0,
) -> PropertyReport:
    """Run ``predicate`` over ``trials`` payloads from ``generate``.

    The run stops at the first falsification or raised exception and records
    enough information to reproduce it deterministically.
    """
    combined_seed = abs(hash(f"{name}:{seed}")) % (2**31)
    rng = random.Random(combined_seed)
    failures: list[PropertyFailure] = []
    for trial in range(trials):
        payload = generate(rng)
        try:
            outcome = bool(predicate(payload))
            error: str | None = None
        except Exception as exc:  # noqa: BLE001 - report and stop deterministically
            outcome = False
            error = f"{type(exc).__name__}: {exc}"
        if not outcome:
            failures.append(
                PropertyFailure(
                    trial=trial,
                    seed=combined_seed,
                    payload=repr(payload) + (f" raised {error}" if error else ""),
                )
            )
            break
    return PropertyReport(name=name, trials=trials, seed=combined_seed, failures=tuple(failures))
