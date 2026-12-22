#!/usr/bin/env bash
# Build the SPA and bundle it into the Python package as static files.
set -euo pipefail
cd "$(dirname "$0")/.."
cd frontend
[ -d node_modules ] || npm install
npm run build
cd ..
rm -rf src/fiboard/static
mkdir -p src/fiboard/static
cp -r frontend/dist/* src/fiboard/static/
echo "Frontend bundled into src/fiboard/static/"
