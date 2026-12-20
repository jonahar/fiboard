#!/usr/bin/env bash
# Build the SPA and bundle it into the Python package as static files.
set -euo pipefail
cd "$(dirname "$0")/.."
cd frontend
[ -d node_modules ] || npm install
npm run build
cd ..
rm -rf src/beanlens/static
mkdir -p src/beanlens/static
cp -r frontend/dist/* src/beanlens/static/
echo "Frontend bundled into src/beanlens/static/"
