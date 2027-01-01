"""Unit and security tests for structured logging (including redaction)."""

from __future__ import annotations

import json
import logging
import sys

import omega.core.logging as omega_logging
from omega.core.logging import JsonFormatter, get_logger


def _make_record(event: str, **extra: object) -> logging.LogRecord:
    return logging.LogRecord(
        name="omega.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=event,
        args=(),
        exc_info=None,
    )


class TestJsonFormatter:
    def test_payload_is_parseable_json_with_required_fields(self) -> None:
        record = _make_record("hello")
        payload = json.loads(JsonFormatter().format(record))
        assert payload["event"] == "hello"
        assert payload["level"] == "INFO"
        assert payload["logger"] == "omega.test"
        assert "timestamp" in payload and "module" in payload

    def test_extra_fields_are_merged_and_sorted_keys(self) -> None:
        record = _make_record("evt")
        record.node = "worker-1"
        record.attempts = 3
        formatted = JsonFormatter().format(record)
        payload = json.loads(formatted)
        assert payload["node"] == "worker-1" and payload["attempts"] == 3
        assert formatted.index("attempts") < formatted.index("event")

    def test_sensitive_keys_are_redacted(self) -> None:
        record = _make_record("login")
        record.token = "super-secret-token"
        record.session_key = "abc"
        record.node = "worker-2"
        formatted = JsonFormatter().format(record)
        payload = json.loads(formatted)
        assert payload["token"] == omega_logging.REDACTED
        assert payload["session_key"] == omega_logging.REDACTED
        assert payload["node"] == "worker-2"
        assert "super-secret-token" not in formatted

    def test_exception_information_is_serialised(self) -> None:
        try:
            raise ValueError("boom")
        except ValueError:
            captured = sys.exc_info()
        record = _make_record("failed")
        record.exc_info = captured  # type: ignore[assignment]
        payload = json.loads(JsonFormatter().format(record))
        assert "exception" in payload and "ValueError" in payload["exception"]


class TestLoggerWiring:
    def test_get_logger_namespaces_under_omega_root(self) -> None:
        assert get_logger("database").name == "omega.database"
        assert get_logger("omega.crypto").name == "omega.crypto"

    def test_configure_then_reset_removes_handlers(self) -> None:
        omega_logging.configure_logging("debug", force=True)
        root = logging.getLogger("omega")
        assert root.handlers and root.level == logging.DEBUG
        omega_logging.reset_logging()
        assert not root.handlers
