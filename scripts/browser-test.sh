#!/usr/bin/env bash
set -euo pipefail
image="${1:?Usage: browser-test.sh IMAGE}"
cleanup() {
  docker rm -fv taskops-test-app taskops-selenium >/dev/null 2>&1 || true
  docker network rm taskops-ci >/dev/null 2>&1 || true
}
cleanup
trap cleanup EXIT
docker network create taskops-ci
docker run -d --name taskops-test-app --network taskops-ci --network-alias test-app \
  -p 127.0.0.1:18080:8080 -e SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')" "$image"
docker run -d --name taskops-selenium --network taskops-ci \
  -p 127.0.0.1:4444:4444 --shm-size=2g selenium/standalone-chrome:4.55.0-20261212
for i in $(seq 1 90); do
  if curl -fsS http://127.0.0.1:18080/healthz >/dev/null && \
     curl -fsS http://127.0.0.1:4444/status | python3 -c 'import json,sys; sys.exit(not json.load(sys.stdin)["value"]["ready"])'; then
    break
  fi
  sleep 2
done
mkdir -p reports
SELENIUM_URL=http://127.0.0.1:4444 APP_URL=http://test-app:8080 \
  .venv/bin/python -m pytest -v e2e --junitxml=reports/selenium.xml
