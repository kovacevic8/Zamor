#!/usr/bin/env bash
# Local smoke test of the production stack (docker-compose.prod.yml). docs/DEPLOYMENT.md "Smoke test".
#
#   deploy/smoke.sh            # or: make prod-smoke
#   KEEP=1 deploy/smoke.sh     # leave the stack running afterwards (then: see the printed `down`)
#
# It never reads the repository's .env files. It writes a throwaway env file with fresh random
# secrets into a private temporary directory, runs the stack under its own compose project name
# (zamor-smoke) and its own host ports and subnet, checks it, and removes everything (`down -v`).
#
# The stub LLM: production refuses LLM_PROVIDER=stub, so the smoke stack runs APP_ENV=staging,
# which applies every production safety check except that one (app/core/config.py
# DEPLOYED_ENVS). A real deployment never sets APP_ENV=staging (deploy/env.production.example).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="${SMOKE_PROJECT:-zamor-smoke}"
HTTP_PORT="${SMOKE_HTTP_PORT:-18080}"
HTTPS_PORT="${SMOKE_HTTPS_PORT:-18443}"
BASE="https://localhost:${HTTPS_PORT}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/zamor-smoke.XXXXXX")"
chmod 700 "$WORK"
ENV_FILE="$WORK/env"
COOKIES="$WORK/cookies"
FAILED=0

rand() { openssl rand -hex "$1"; }

umask 077
cat >"$ENV_FILE" <<ENV
ZAMOR_ENV_FILE=$ENV_FILE
ZAMOR_VERSION=smoke
SITE_ADDRESS=localhost
HSTS=off
ZAMOR_HTTP_PORT=$HTTP_PORT
ZAMOR_HTTPS_PORT=$HTTPS_PORT
ZAMOR_SUBNET=172.30.59.0/24
ZAMOR_PROXY_IP=172.30.59.10
POSTGRES_USER=athleteos
POSTGRES_PASSWORD=$(rand 24)
POSTGRES_DB=athleteos
APP_ENV=staging
JWT_SECRET=$(rand 32)
RATE_LIMIT_PEPPER=$(rand 32)
COOKIE_SECURE=true
CORS_ORIGINS=["$BASE"]
LLM_PROVIDER=stub
UVICORN_WORKERS=2
SIGNUP_IP_RATE_LIMIT_ATTEMPTS=3
ENV

compose() {
  docker compose -p "$PROJECT" --env-file "$ENV_FILE" -f "$ROOT/docker-compose.prod.yml" "$@"
}

cleanup() {
  local code=$?
  if [[ "$FAILED" != 0 || "$code" != 0 ]]; then
    echo "--- last log lines (no secrets: the app logs ids and counts only) ---"
    compose logs --tail 40 2>/dev/null || true
  fi
  if [[ "${KEEP:-0}" == 1 ]]; then
    echo "KEEP=1: stack left running. Remove with:"
    echo "  docker compose -p $PROJECT --env-file $ENV_FILE -f $ROOT/docker-compose.prod.yml down -v"
  else
    compose down -v --remove-orphans >/dev/null 2>&1 || true
    rm -rf "$WORK"
  fi
  exit "$code"
}
trap cleanup EXIT

pass() { printf 'PASS  %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1"; FAILED=1; }
check() { # check <description> <expected> <actual>
  if [[ "$2" == "$3" ]]; then pass "$1 ($3)"; else fail "$1 (expected $2, got $3)"; fi
}
code() { curl -sk -o /dev/null -w '%{http_code}' "$@"; }

echo "== compose config"
compose config --quiet && pass "docker compose config"

echo "== build and start (project $PROJECT, https://localhost:$HTTPS_PORT)"
compose up -d --build --quiet-pull 2>&1 | tail -n 5

echo "== wait for health"
for _ in $(seq 1 90); do
  if [[ "$(code "$BASE/api/v1/health")" == 200 && "$(code "$BASE/")" == 200 ]]; then break; fi
  sleep 2
done

echo "== checks"
check "GET / via proxy" 200 "$(code "$BASE/")"
check "GET /api/v1/health via proxy" 200 "$(code "$BASE/api/v1/health")"
check "http redirects to https" 308 "$(code "http://localhost:$HTTP_PORT/")"

headers="$(curl -sk -D - -o /dev/null "$BASE/")"
for h in "x-content-type-options: nosniff" \
         "x-frame-options: DENY" "referrer-policy: strict-origin-when-cross-origin" \
         "permissions-policy: camera=(), microphone=(self)"; do
  if grep -qi "^$h" <<<"$headers"; then pass "header ${h%%:*}"; else fail "header ${h%%:*}"; fi
done
if grep -qi '^strict-transport-security' <<<"$headers"; then fail "no HSTS on localhost"; else
  pass "no HSTS on localhost (HSTS=off)"; fi
if grep -qi '^server:' <<<"$headers"; then fail "Server header removed"; else pass "Server header removed"; fi

# Content-Security-Policy: pages carry exactly one policy, the frontend's per-request nonce policy
# (Caddy's fallback must not be added on top); /api responses get Caddy's lockdown fallback.
csp_of() { grep -i '^content-security-policy:' <<<"$1" | sed 's/^[^:]*: *//' | tr -d '\r'; }
page_csp="$(csp_of "$headers")"
check "page has exactly one Content-Security-Policy header" 1 \
  "$(grep -ci '^content-security-policy:' <<<"$headers" || true)"
script_src="$(tr ';' '\n' <<<"$page_csp" | sed 's/^ *//' | grep '^script-src' || true)"
if grep -q "'nonce-" <<<"$script_src" && grep -q "'strict-dynamic'" <<<"$script_src"; then
  pass "page script-src has a nonce and 'strict-dynamic'"; else fail "page script-src has a nonce and 'strict-dynamic' ($script_src)"; fi
if grep -q "'unsafe-inline'" <<<"$script_src"; then fail "page script-src has no 'unsafe-inline'"; else
  pass "page script-src has no 'unsafe-inline'"; fi
nonce1="$(grep -o "'nonce-[^']*'" <<<"$script_src" | head -n1)"
nonce2="$(csp_of "$(curl -sk -D - -o /dev/null "$BASE/")" | grep -o "'nonce-[^']*'" | head -n1)"
if [[ -n "$nonce1" && -n "$nonce2" && "$nonce1" != "$nonce2" ]]; then
  pass "nonce differs between two page requests"; else fail "nonce differs between two page requests"; fi
api_headers="$(curl -sk -D - -o /dev/null "$BASE/api/v1/health")"
check "/api response has exactly one Content-Security-Policy header" 1 \
  "$(grep -ci '^content-security-policy:' <<<"$api_headers" || true)"
check "/api response gets the proxy's fallback policy" \
  "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'" "$(csp_of "$api_headers")"

icon_headers="$(curl -sk -D - -o /dev/null "$BASE/icon.svg")"
check "static file (/icon.svg) gets the proxy's fallback policy" \
  "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'" "$(csp_of "$icon_headers")"

check "FastAPI docs not exposed (/docs is the frontend's 404)" 404 "$(code "$BASE/docs")"

email="smoke-$(rand 4)@example.com"
password="smoke-$(rand 8)"
signup_body() { printf '{"email":"%s","password":"%s","display_name":"Smoke","date_of_birth":"1990-01-01","timezone":"UTC"}' "$1" "$password"; }

check "signup (sets cookie)" 201 "$(code -c "$COOKIES" -H 'content-type: application/json' \
  --data "$(signup_body "$email")" "$BASE/api/v1/auth/signup")"
if grep -q athleteos_access "$COOKIES" && grep -q '^#HttpOnly_localhost' "$COOKIES"; then
  pass "auth cookie is HttpOnly"; else fail "auth cookie is HttpOnly"; fi
if awk '$0 ~ /athleteos_access/ {print $4}' "$COOKIES" | grep -q TRUE; then
  pass "auth cookie is Secure"; else fail "auth cookie is Secure"; fi
rm -f "$COOKIES"
login_code="$(curl -sk -o "$WORK/login.json" -w '%{http_code}' -c "$COOKIES" \
  -H 'content-type: application/json' \
  --data "$(printf '{"email":"%s","password":"%s"}' "$email" "$password")" "$BASE/api/v1/auth/login")"
check "login" 200 "$login_code"
[[ "$login_code" == 200 ]] || cat "$WORK/login.json"  # error bodies never echo the input
check "GET /auth/me with the login cookie" 200 "$(code -b "$COOKIES" "$BASE/api/v1/auth/me")"
check "GET /auth/me without a cookie" 401 "$(code "$BASE/api/v1/auth/me")"

# Client-supplied X-Forwarded-For must not change the per-IP signup bucket. The smoke env sets
# SIGNUP_IP_RATE_LIMIT_ATTEMPTS=3; the signup above was attempt 1 from this client.
codes=""
for i in 1 2 3; do
  codes+="$(code -H 'content-type: application/json' -H "X-Forwarded-For: 203.0.113.$i" \
    --data "$(signup_body "smoke-$(rand 4)@example.com")" "$BASE/api/v1/auth/signup") "
done
check "spoofed X-Forwarded-For shares the real client's signup bucket" "201 201 429 " "$codes"

head -c $((3 * 1024 * 1024)) /dev/zero | tr '\0' 'a' | sed 's/^/{"email":"/; s/$/"}/' >"$WORK/big.json"
check "3 MB JSON to /api/v1/auth/login is rejected at the proxy" 413 "$(code \
  -H 'content-type: application/json' --data-binary "@$WORK/big.json" "$BASE/api/v1/auth/login")"
# Zip magic followed by 3 MB of noise: accepted as a zip upload, streamed in full, then refused as
# not a readable export (the backend's own 422, proving the body passed the proxy).
{ printf 'PK\003\004'; head -c $((3 * 1024 * 1024)) /dev/urandom; } >"$WORK/export.zip"
import_out="$(curl -sk -b "$COOKIES" -w '\n%{http_code}' -F "file=@$WORK/export.zip;type=application/zip" \
  "$BASE/api/v1/imports/apple-health")"
import_code="$(tail -n1 <<<"$import_out")"
check "3 MB upload to the import route reaches the backend (422 invalid_import, not 413)" 422 "$import_code"
if grep -q '"invalid_import"' <<<"$import_out"; then pass "import answer is the backend's error body"; else
  fail "import answer is the backend's error body"; fi

check "migrate exited 0" 0 "$(docker inspect -f '{{.State.ExitCode}}' "$(compose ps -a -q migrate)")"
check "jobs service running" running "$(docker inspect -f '{{.State.Status}}' "$(compose ps -q jobs)")"
for _ in $(seq 1 30); do
  compose logs jobs 2>/dev/null | grep -q 'scheduler daily job' && break
  sleep 2
done
if compose logs jobs 2>/dev/null | grep -q 'scheduler daily job status=success'; then
  pass "jobs ran the daily job at start (status=success)"; else fail "jobs ran the daily job at start"; fi

check "backend runs as non-root uid" 10001 "$(compose exec -T backend id -u | tr -d '\r')"
check "frontend runs as non-root uid" 1000 "$(compose exec -T frontend id -u | tr -d '\r')"
check "only the proxy publishes ports" "" "$(compose ps --format '{{.Service}} {{.Publishers}}' \
  | grep -v '^proxy ' | grep -E '[0-9]+->[0-9]+' || true)"

# The production guard: the same configuration with APP_ENV=production must refuse to start
# (LLM_PROVIDER=stub is not allowed there).
if compose run --rm --no-deps -T -e APP_ENV=production backend \
    python -c 'from app.core.config import Settings; Settings()' >/dev/null 2>&1; then
  fail "APP_ENV=production with the stub LLM refuses to start"
else
  pass "APP_ENV=production with the stub LLM refuses to start"
fi

# Placeholder secrets from deploy/env.production.example are refused (even in staging), and
# production requires its own RATE_LIMIT_PEPPER.
# Only the setting name is matched; the output is never printed.
refused() { # refused <expected fragment> <extra compose run args...>
  local fragment="$1" out; shift
  out="$(compose run --rm --no-deps -T "$@" backend \
    python -c 'from app.core.config import Settings; Settings()' 2>&1 || true)"
  grep -q "$fragment" <<<"$out"
}
if refused "JWT_SECRET must not be a placeholder" -e JWT_SECRET=REPLACE_ME_0123456789abcdef0123456789abcdef; then
  pass "a REPLACE_ME JWT_SECRET refuses to start"
else
  fail "a REPLACE_ME JWT_SECRET refuses to start"
fi
if refused "RATE_LIMIT_PEPPER must be set" -e APP_ENV=production -e LLM_PROVIDER=anthropic \
    -e ANTHROPIC_API_KEY=sk-smoke-not-a-key -e RATE_LIMIT_PEPPER=; then
  pass "APP_ENV=production without RATE_LIMIT_PEPPER refuses to start"
else
  fail "APP_ENV=production without RATE_LIMIT_PEPPER refuses to start"
fi
check "proxy root filesystem is read-only" true "$(docker inspect -f '{{.HostConfig.ReadonlyRootfs}}' "$(compose ps -q proxy)")"
check "db drops every capability it does not add back" "[ALL]" \
  "$(docker inspect -f '{{.HostConfig.CapDrop}}' "$(compose ps -q db)")"

# KEEP=1: the stack stays up for follow-up runs (e.g. `E2E_BASE_URL=https://localhost:18443
# npx playwright test e2e/csp.spec.ts`), which sign up. The signup-limit checks above used up this
# client's per-IP signup bucket, so clear the smoke DB's rate-limit counters. Only a row count is
# printed (psql over the container's local socket; no password is passed or shown).
if [[ "${KEEP:-0}" == 1 ]]; then
  cleared="$(compose exec -T db sh -c \
    'psql -qtA -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "WITH d AS (DELETE FROM rate_limit_events RETURNING 1) SELECT count(*) FROM d"' \
    2>/dev/null | tr -d '\r' || true)"
  if [[ "$cleared" =~ ^[0-9]+$ ]]; then pass "KEEP=1: cleared rate_limit_events ($cleared rows)"; else
    fail "KEEP=1: cleared rate_limit_events"; fi
fi

if [[ "$FAILED" != 0 ]]; then echo "SMOKE TEST FAILED"; exit 1; fi
echo "SMOKE TEST PASSED"
