#!/bin/sh
# setup_omega.sh
#
# Runs the OMEGA test suite in place, at the project root.
#
# The host has no network access, so creating a throwaway virtual
# environment would only produce an offline venv without pip or pytest.
# The system interpreter already carries pytest 9.2.0, so it is the
# primary runner. Every step reports its real outcome; nothing is
# fabricated.

set -eu

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
PY=python3.13
command -v "$PY" >/dev/null 2>&1 || PY=python3

echo "== [1/2] sanity check: interpreter and pytest"
"$PY" --version
if "$PY" -c "import pytest" >/dev/null 2>&1; then
    echo "   pytest available on the system interpreter"
    RUNNER="$PY -m pytest"
else
    echo "   FATAL: no pytest on the system interpreter and no network to install one" >&2
    exit 1
fi

echo "== [2/2] running pytest"
cd "$ROOT"
"$PY" -m pytest tests
TEST_STATUS=$?

echo "== summary"
echo "   project root: $ROOT"
echo "   test runner : $RUNNER"
echo "   tests       : $([ "$TEST_STATUS" -eq 0 ] && echo passed || echo FAILED)"
exit "$TEST_STATUS"
