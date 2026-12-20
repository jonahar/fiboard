#!/usr/bin/env bash
# Fail if the generated TypeScript client drifts from the backend contract.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
uv run python scripts/dump-openapi.py >/dev/null
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
(cd frontend && npx openapi-typescript ../openapi.json -o "$tmp" >/dev/null)
if ! diff -q "$tmp" frontend/src/api-types.ts >/dev/null; then
  echo "API client drift: run ./scripts/generate-api-client.sh" >&2
  exit 1
fi
echo "API client up to date."
