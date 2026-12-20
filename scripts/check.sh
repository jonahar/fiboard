#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/bin:$PATH"
uv run ruff check src tests
uv run mypy src
uv run pytest -q
if [ -f frontend/package.json ]; then
  (cd frontend && npm run typecheck && npm test -- --run && npm run build)
  ./scripts/check-api-client.sh
fi
echo "All checks passed."
