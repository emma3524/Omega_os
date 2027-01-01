"""Unit and error-path tests for configuration loading."""

from __future__ import annotations

import json

import pytest

from omega.config import ConfigError, OmegaConfig, config_field_names


class TestDefaultsAndRoundTrip:
    def test_defaults_round_trip_through_json(self) -> None:
        config = OmegaConfig()
        restored = OmegaConfig.from_mapping(json.loads(config.to_json()))
        assert restored == config
        assert hash(restored) == hash(config)

    def test_field_names_cover_every_slot(self) -> None:
        assert set(config_field_names()) == set(OmegaConfig.__slots__)


class TestValidation:
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("log_level", "verbose"),
            ("scheduler_policy", "lottery"),
            ("vm_stack_limit", 0),
            ("vm_heap_bytes", -1),
            ("cluster_port", 80),
            ("seed", -3),
        ],
    )
    def test_invalid_values_rejected(self, field: str, value: object) -> None:
        with pytest.raises(ConfigError) as excinfo:
            OmegaConfig.from_mapping({field: value})
        assert excinfo.value.field == field

    def test_unknown_key_rejected(self) -> None:
        with pytest.raises(ConfigError) as excinfo:
            OmegaConfig.from_mapping({"nope": 1})
        assert "unknown configuration key" in excinfo.value.reason

    def test_gc_enabled_requires_bool(self) -> None:
        with pytest.raises(ConfigError):
            OmegaConfig.from_mapping({"gc_enabled": "maybe"})


class TestEnvironmentOverrides:
    def test_bool_int_and_string_overrides_apply(self) -> None:
        config = OmegaConfig.load(env={
            "OMEGA_LOG_LEVEL": "debug",
            "OMEGA_GC_ENABLED": "off",
            "OMEGA_VM_STACK_LIMIT": "42",
            "OMEGA_SCHEDULER_POLICY": "sjf",
            "OMEGA_SEED": "7",
        })
        assert config.log_level == "debug"
        assert config.gc_enabled is False
        assert config.vm_stack_limit == 42
        assert config.scheduler_policy == "sjf"
        assert config.seed == 7

    def test_bad_integer_override_reports_field(self) -> None:
        with pytest.raises(ConfigError) as excinfo:
            OmegaConfig.load(env={"OMEGA_CLUSTER_PORT": "http"})
        assert excinfo.value.field == "cluster_port"

    def test_unknown_override_rejected(self) -> None:
        with pytest.raises(ConfigError):
            OmegaConfig.load(env={"OMEGA_TOTALLY_UNKNOWN": "1"})

    def test_non_omega_env_ignored(self) -> None:
        config = OmegaConfig.load(env={"PATH": "/bin", "UNRELATED": "x"})
        assert config == OmegaConfig()


class TestFileLoading:
    def test_missing_file_raises_config_error(self, tmp_path) -> None:
        with pytest.raises(ConfigError):
            OmegaConfig.load(str(tmp_path / "absent.json"))

    def test_valid_file_overrides_defaults(self, tmp_path) -> None:
        path = tmp_path / "omega.json"
        path.write_text(json.dumps({"vm_heap_bytes": 1024, "cluster_port": 9000}))
        config = OmegaConfig.load(str(path))
        assert config.vm_heap_bytes == 1024 and config.cluster_port == 9000

    def test_environment_beats_file(self, tmp_path) -> None:
        path = tmp_path / "omega.json"
        path.write_text(json.dumps({"seed": 1}))
        config = OmegaConfig.load(str(path), env={"OMEGA_SEED": "5"})
        assert config.seed == 5

    def test_non_object_json_rejected(self, tmp_path) -> None:
        path = tmp_path / "omega.json"
        path.write_text("[1, 2, 3]")
        with pytest.raises(ConfigError):
            OmegaConfig.load(str(path))
