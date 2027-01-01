"""Validated configuration loading for every OMEGA subsystem.

Configuration merges, in increasing precedence: built-in defaults, a JSON
file (``omega.json`` or a path given with ``--config``), then ``OMEGA_*``
environment variables. Unknown keys and out-of-range values are rejected
with actionable messages instead of being silently ignored.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

_ENV_PREFIX = "OMEGA_"
_LOG_LEVELS = frozenset({"debug", "info", "warning", "error"})
_SCHEDULER_POLICIES = frozenset({"round_robin", "priority", "sjf"})


class ConfigError(Exception):
    """Raised when configuration input is invalid."""

    def __init__(self, field_name: str, reason: str) -> None:
        self.field = field_name
        self.reason = reason
        super().__init__(f"invalid configuration for {field_name!r}: {reason}")


class OmegaConfig:
    """Immutable runtime configuration shared by all subsystems."""

    __slots__ = (
        "log_level",
        "database_path",
        "vm_stack_limit",
        "vm_heap_bytes",
        "gc_enabled",
        "scheduler_policy",
        "cluster_port",
        "seed",
    )

    def __init__(
        self,
        *,
        log_level: str = "info",
        database_path: str = "omega_data",
        vm_stack_limit: int = 10_000,
        vm_heap_bytes: int = 64 * 1024 * 1024,
        gc_enabled: bool = True,
        scheduler_policy: str = "round_robin",
        cluster_port: int = 7400,
        seed: int = 0,
    ) -> None:
        self._validate(
            log_level=log_level,
            database_path=database_path,
            vm_stack_limit=vm_stack_limit,
            vm_heap_bytes=vm_heap_bytes,
            gc_enabled=gc_enabled,
            scheduler_policy=scheduler_policy,
            cluster_port=cluster_port,
            seed=seed,
        )
        self.log_level = log_level
        self.database_path = database_path
        self.vm_stack_limit = vm_stack_limit
        self.vm_heap_bytes = vm_heap_bytes
        self.gc_enabled = gc_enabled
        self.scheduler_policy = scheduler_policy
        self.cluster_port = cluster_port
        self.seed = seed

    # -- validation -----------------------------------------------------
    @staticmethod
    def _validate(**values: Any) -> None:
        if values["log_level"] not in _LOG_LEVELS:
            raise ConfigError(
                "log_level",
                f"expected one of {sorted(_LOG_LEVELS)}, got {values['log_level']!r}",
            )
        if not isinstance(values["database_path"], str) or not values["database_path"]:
            raise ConfigError("database_path", "expected a non-empty string")
        if not isinstance(values["vm_stack_limit"], int) or values["vm_stack_limit"] <= 0:
            raise ConfigError("vm_stack_limit", "expected a positive integer")
        if not isinstance(values["vm_heap_bytes"], int) or values["vm_heap_bytes"] <= 0:
            raise ConfigError("vm_heap_bytes", "expected a positive integer")
        if not isinstance(values["gc_enabled"], bool):
            raise ConfigError("gc_enabled", "expected a boolean")
        if values["scheduler_policy"] not in _SCHEDULER_POLICIES:
            raise ConfigError(
                "scheduler_policy",
                f"expected one of {sorted(_SCHEDULER_POLICIES)}, "
                f"got {values['scheduler_policy']!r}",
            )
        if not isinstance(values["cluster_port"], int) or not (1024 <= values["cluster_port"] <= 65535):
            raise ConfigError("cluster_port", "expected an integer in [1024, 65535]")
        if not isinstance(values["seed"], int) or values["seed"] < 0:
            raise ConfigError("seed", "expected a non-negative integer")

    # -- construction and serialisation ---------------------------------
    @classmethod
    def from_mapping(cls, mapping: Mapping[str, Any]) -> "OmegaConfig":
        known = {slot for slot in cls.__slots__}
        unknown = sorted(set(mapping) - known)
        if unknown:
            raise ConfigError(unknown[0], f"unknown configuration key(s): {unknown}")
        return cls(**{key: value for key, value in mapping.items()})

    def to_dict(self) -> dict[str, Any]:
        return {slot: getattr(self, slot) for slot in self.__slots__}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, indent=2)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"OmegaConfig({self.to_json()!r})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, OmegaConfig) and self.to_dict() == other.to_dict()

    def __hash__(self) -> int:
        return hash(tuple(sorted(self.to_dict().items())))

    # -- loading --------------------------------------------------------
    @classmethod
    def load(
        cls,
        path: str | os.PathLike[str] | None = None,
        *,
        env: Mapping[str, str] | None = None,
    ) -> "OmegaConfig":
        """Load defaults, then an optional JSON file, then environment overrides."""
        merged: dict[str, Any] = {}
        if path is None:
            candidate = Path("omega.json")
            path = str(candidate) if candidate.exists() else None
        if path is not None:
            file_path = Path(path)
            if not file_path.exists():
                raise ConfigError("config_path", f"configuration file {path!r} does not exist")
            try:
                loaded = json.loads(file_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ConfigError("config_path", f"cannot read {path!r}: {exc}") from exc
            if not isinstance(loaded, dict):
                raise ConfigError("config_path", "top-level JSON value must be an object")
            merged.update(loaded)
        merged.update(cls._environment_overrides(env if env is not None else os.environ))
        return cls.from_mapping(merged)

    @classmethod
    def _environment_overrides(cls, env: Mapping[str, str]) -> dict[str, Any]:
        overrides: dict[str, Any] = {}
        for key, value in env.items():
            if not key.startswith(_ENV_PREFIX):
                continue
            name = key[len(_ENV_PREFIX):].lower()
            if name == "gc_enabled":
                overrides[name] = cls._parse_bool(name, value)
            elif name in {"vm_stack_limit", "vm_heap_bytes", "cluster_port", "seed"}:
                try:
                    overrides[name] = int(value)
                except ValueError as exc:
                    raise ConfigError(name, f"expected an integer, got {value!r}") from exc
            elif name in {"log_level", "database_path", "scheduler_policy"}:
                overrides[name] = value
            else:
                raise ConfigError(name, f"unknown environment override {key}")
        return overrides

    @staticmethod
    def _parse_bool(name: str, value: str) -> bool:
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off"}:
            return False
        raise ConfigError(name, f"expected a boolean, got {value!r}")


def config_field_names() -> tuple[str, ...]:
    """Return the accepted configuration keys (used by CLI help and tests)."""
    return tuple(sorted(OmegaConfig.__slots__))
