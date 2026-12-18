#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -d flaskr ] || [ -d tests ]; then
  echo "flaskr/ or tests/ already exists; refusing to overwrite."
  exit 1
fi
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git clone --depth 1 --branch 3.1.3 https://github.com/pallets/flask.git "$tmp/flask"
cp -a "$tmp/flask/examples/tutorial/flaskr" .
cp -a "$tmp/flask/examples/tutorial/tests" .
find "$tmp/flask" -maxdepth 1 -iname 'license*' -type f -exec cp {} LICENSE.upstream \;
{
  echo "Application: Flaskr from https://github.com/pallets/flask"
  echo "Tag: 3.1.3"
  echo "Commit: $(git -C "$tmp/flask" rev-parse HEAD)"
  echo "Application and upstream tests are from Pallets; DevOps integration files are separate."
} > UPSTREAM.md
