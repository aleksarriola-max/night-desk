#!/usr/bin/env bash
# The gate every change must pass before commit: tests (incl. contract guards), byte-compile, and a secret/PII scan of tracked files.
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== compile";  python3 -m compileall -q remote nightdesk scripts
echo "== tests";    python3 -m pytest tests -q
echo "== secrets";  if git ls-files -z | xargs -0 grep -InE '(ARCHIL_API_KEY *= *[A-Za-z0-9_-]{16,}|key-[A-Za-z0-9]{20,}|[A-Za-z0-9._%+-]+@(gmail|outlook|yahoo|hotmail)\.com)' ; then echo "SECRET/PII FOUND"; exit 1; fi
if git ls-files | grep -E '(^|/)\.env$'; then echo ".env is tracked"; exit 1; fi
echo "GATE PASSED"
