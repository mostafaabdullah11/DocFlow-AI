#!/usr/bin/env bash

# ==========================================
# DOCFLOW AI - POST-DEPLOYMENT SMOKE TEST
# OPS-01 §T. Infrastructure smoke verification.
# ==========================================
#
# Verifies that a running environment (local Compose, staging or production)
# is wired correctly. It is NOT the QA functional suite.
#
# Usage:
#   bash devops/scripts/smoke-test.sh
#
# Environment:
#   BACKEND_URL      default http://127.0.0.1:8000  (Compose: same; Nginx: http://host/api)
#   FRONTEND_URL     default http://127.0.0.1:8080
#   SMOKE_EMAIL      dedicated smoke-test account (recommended outside local runs)
#   SMOKE_PASSWORD   password of that account (never commit it)
#   SMOKE_DOCUMENT   fictional PDF used for the upload check
#   SMOKE_OCR_IMAGE  fictional image used for the OCR runtime check
#   SMOKE_LOG_COMMAND  command that prints recent backend logs,
#                      default "docker compose logs --tail=20 backend"
#   SMOKE_TIMEOUT    seconds to wait for background extraction (default 120)
#
# Without SMOKE_EMAIL a uniquely named fictional company is registered for
# every run. Use that mode only on disposable or staging databases; on
# production configure a dedicated account so data does not accumulate.
#
# Exit code 0 = all checks passed; non-zero = deployment must be investigated.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

BACKEND_URL="${BACKEND_URL:-http://127.0.0.1:8000}"
FRONTEND_URL="${FRONTEND_URL:-http://127.0.0.1:8080}"
SMOKE_DOCUMENT="${SMOKE_DOCUMENT:-$ROOT/ai-eval/documents/invoice_with_items_01.pdf}"
SMOKE_OCR_IMAGE="${SMOKE_OCR_IMAGE:-$ROOT/ai-eval/documents/invoice_png_clear_11.png}"
SMOKE_LOG_COMMAND="${SMOKE_LOG_COMMAND:-docker compose logs --tail=20 backend}"
SMOKE_TIMEOUT="${SMOKE_TIMEOUT:-120}"

PASSED=0
FAILED=0

pass() { PASSED=$((PASSED + 1)); printf 'PASS  %s\n' "$1"; }
fail() { FAILED=$((FAILED + 1)); printf 'FAIL  %s\n' "$1" >&2; }

for dependency in curl sed grep; do
    if ! command -v "$dependency" >/dev/null 2>&1; then
        echo "Required dependency missing: $dependency" >&2
        exit 2
    fi
done

# HTTP status of a request; body goes to $BODY_FILE.
BODY_FILE="$(mktemp)"
trap 'rm -f "$BODY_FILE"' EXIT

http() {
    curl --silent --show-error --max-time 30 \
        --output "$BODY_FILE" --write-out '%{http_code}' "$@" 2>/dev/null || true
}

json_value() {
    # Minimal JSON string extraction without jq: json_value key < body
    sed -n "s/.*\"$1\":\"\([^\"]*\)\".*/\1/p" | head -n 1
}

echo "DocFlow AI smoke test"
echo "  backend:  $BACKEND_URL"
echo "  frontend: $FRONTEND_URL"
echo

# 1. Backend health endpoint responds.
code="$(http "$BACKEND_URL/health")"
if [[ "$code" == "200" ]] && grep -q '"status":"ok"' "$BODY_FILE"; then
    pass "1  backend /health responds"
else
    fail "1  backend /health returned $code"
fi

# 3 + 7. Database connection, migrations and persistent configuration.
code="$(http "$BACKEND_URL/ready")"
if [[ "$code" == "200" ]] && grep -q '"database":"connected"' "$BODY_FILE" \
    && grep -q '"schema":"ready"' "$BODY_FILE"; then
    pass "3  database connected and schema migrated (/ready)"
    pass "7  deployment configuration loaded (AUTH_STORAGE=postgres)"
else
    fail "3  /ready returned $code: $(head -c 200 "$BODY_FILE")"
    fail "7  deployment configuration not ready (expected persistent PostgreSQL storage)"
fi

# 2. Frontend URL responds with the application shell.
code="$(http "$FRONTEND_URL/")"
if [[ "$code" == "200" ]] && grep -qi '<div id="root"' "$BODY_FILE"; then
    pass "2  frontend responds with the application shell"
else
    fail "2  frontend returned $code"
fi

# 4. Authentication API reachable (bad credentials must be rejected, not crash).
code="$(http -X POST -H 'Content-Type: application/json' \
    -d '{"email":"smoke-nobody@example.com","password":"not-a-real-password"}' \
    "$BACKEND_URL/auth/login")"
if [[ "$code" == "401" ]]; then
    pass "4  authentication API reachable (invalid login rejected with 401)"
else
    fail "4  /auth/login returned $code for invalid credentials"
fi

# Obtain a token for the authenticated checks.
if [[ -n "${SMOKE_EMAIL:-}" ]]; then
    EMAIL="$SMOKE_EMAIL"
    PASSWORD="${SMOKE_PASSWORD:?Set SMOKE_PASSWORD together with SMOKE_EMAIL}"
else
    STAMP="$(date +%s)-$RANDOM"
    EMAIL="smoke-$STAMP@example.com"
    PASSWORD="Smoke-Fixture-Passw0rd!"
    code="$(http -X POST -H 'Content-Type: application/json' \
        -d "{\"company_name\":\"Smoke Test Co $STAMP\",\"admin_full_name\":\"Smoke Test Admin\",\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" \
        "$BACKEND_URL/auth/register-company")"
    [[ "$code" == "201" ]] || fail "4  fictional smoke company could not be registered ($code)"
fi

code="$(http -X POST -H 'Content-Type: application/json' \
    -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" "$BACKEND_URL/auth/login")"
TOKEN="$(json_value access_token < "$BODY_FILE")"
if [[ "$code" == "200" && -n "$TOKEN" ]]; then
    pass "4  smoke account can log in"
else
    fail "4  smoke account login returned $code"
fi

upload_and_wait() {
    # upload_and_wait <file> <mime> -> sets FINAL (final status) and DOC_ID
    local file="$1" mime="$2" status="" waited=0
    FINAL=""
    DOC_ID=""
    # Upload from the file's directory: portable across Linux and Git Bash path handling.
    code="$(cd "$(dirname "$file")" && http -X POST -H "Authorization: Bearer $TOKEN" \
        -F document_type=INVOICE -F "file=@$(basename "$file");type=$mime" "$BACKEND_URL/documents")"
    if [[ "$code" != "201" ]]; then
        FINAL="UPLOAD_$code"
        return
    fi
    DOC_ID="$(json_value document_id < "$BODY_FILE")"
    while (( waited < SMOKE_TIMEOUT )); do
        http -H "Authorization: Bearer $TOKEN" "$BACKEND_URL/documents/$DOC_ID/status" >/dev/null
        status="$(json_value status < "$BODY_FILE")"
        case "$status" in
            UPLOADED|PROCESSING|"") sleep 2; waited=$((waited + 2)) ;;
            *) break ;;
        esac
    done
    FINAL="$status"
}

# 5 + 6. Upload reachable and the processing workflow completes.
if [[ -n "$TOKEN" && -f "$SMOKE_DOCUMENT" ]]; then
    upload_and_wait "$SMOKE_DOCUMENT" application/pdf; final="$FINAL"
    case "$final" in
        UPLOAD_*) fail "5  document upload returned ${final#UPLOAD_}" ;;
        PENDING_REVIEW|REVIEW_REQUIRED|PROCESSED)
            pass "5  document upload accepted"
            pass "6  processing workflow finished ($final)" ;;
        FAILED)
            pass "5  document upload accepted"
            fail "6  processing of a valid PDF ended FAILED (check AI dependencies)" ;;
        *)  pass "5  document upload accepted"
            fail "6  processing did not finish within ${SMOKE_TIMEOUT}s (status: ${final:-unknown})" ;;
    esac
else
    fail "5  upload check skipped: no token or missing $SMOKE_DOCUMENT"
fi

# 8. OCR runtime available (image documents need Tesseract).
if [[ -n "$TOKEN" && -f "$SMOKE_OCR_IMAGE" ]]; then
    upload_and_wait "$SMOKE_OCR_IMAGE" image/png; final="$FINAL"
    if [[ "$final" == "PENDING_REVIEW" || "$final" == "REVIEW_REQUIRED" ]]; then
        http -H "Authorization: Bearer $TOKEN" "$BACKEND_URL/documents/$DOC_ID/ocr-text" >/dev/null
        if grep -qiE 'invoice|total' "$BODY_FILE"; then
            pass "8  OCR runtime extracted text from an image"
        else
            fail "8  OCR produced no readable text (is tesseract-ocr installed?)"
        fi
    else
        fail "8  image processing ended with status ${final:-unknown}"
    fi
else
    fail "8  OCR check skipped: no token or missing $SMOKE_OCR_IMAGE"
fi

# 9. Application still healthy after the workload (did not fail after start).
code="$(http "$BACKEND_URL/ready")"
if [[ "$code" == "200" ]]; then
    pass "9  application still ready after the smoke workload"
else
    fail "9  application became unhealthy ($code)"
fi

# 10. Basic application logs can be accessed.
if [[ "$SMOKE_LOG_COMMAND" == "skip" ]]; then
    echo "SKIP  10 log access check disabled (SMOKE_LOG_COMMAND=skip)"
elif bash -c "$SMOKE_LOG_COMMAND" >/dev/null 2>&1; then
    pass "10 application logs are accessible ($SMOKE_LOG_COMMAND)"
else
    fail "10 application logs not accessible with: $SMOKE_LOG_COMMAND"
fi

echo
echo "Smoke test result: $PASSED passed, $FAILED failed"
(( FAILED == 0 ))
