#!/usr/bin/env bash
# PostToolUse hook: auto-format Python files after Claude edits them.
# Never blocks (always exits 0) so a missing tool can't break the session.
set -u
INPUT="$(cat)"
FILE="$(printf '%s' "$INPUT" | python3 -c 'import json,sys
try:
    d = json.load(sys.stdin)
    print((d.get("tool_input") or {}).get("file_path", ""))
except Exception:
    print("")' 2>/dev/null)"
case "$FILE" in
  *.py)
    ROOT="${CLAUDE_PROJECT_DIR:-$(pwd)}"
    if command -v uv >/dev/null 2>&1 && [ -f "$ROOT/backend/pyproject.toml" ]; then
      (cd "$ROOT/backend" && uv run --quiet ruff format "$FILE" >/dev/null 2>&1 && \
       uv run --quiet ruff check --fix --quiet "$FILE" >/dev/null 2>&1) || true
    fi
    ;;
esac
exit 0
