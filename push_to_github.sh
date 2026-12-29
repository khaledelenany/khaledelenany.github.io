#!/usr/bin/env bash
# Push this folder to a GitHub repo and publish it with GitHub Pages (Actions build).
#
#   bash push_to_github.sh <token-file> <owner> <repo>
#
# Token: a classic personal access token with the `repo` and `workflow` scopes.
# Never echo the token; it is read from the file into a variable and used only in headers.
set -euo pipefail

TOKEN_FILE="${1:?token file}"
OWNER="${2:?owner}"
REPO="${3:?repo}"
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
API="https://api.github.com"
TOKEN="$(cat "$TOKEN_FILE")"
AUTH=(-H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json" -H "X-GitHub-Api-Version: 2022-11-28")

api() { curl -sS "${AUTH[@]}" "$@"; }

echo "== account =="
api "$API/user" | jq -c '{login, name, email, plan: .plan.name}'
LOGIN="$(api "$API/user" | jq -r .login)"
if [ "$LOGIN" != "$OWNER" ]; then
  echo "!! token belongs to '$LOGIN', not '$OWNER' — stopping so nothing lands on the wrong account"
  exit 3
fi

echo "== repository =="
code=$(curl -sS -o /tmp/repo.json -w '%{http_code}' "${AUTH[@]}" "$API/repos/$OWNER/$REPO")
if [ "$code" = "404" ]; then
  api -X POST "$API/user/repos" \
    -d "{\"name\":\"$REPO\",\"description\":\"Archive site built with Instinct\",\"homepage\":\"https://$OWNER.github.io/\",\"private\":false,\"has_issues\":true,\"auto_init\":true}" \
    | jq -c '{full_name, html_url, default_branch, private}'
  sleep 2
else
  jq -c '{full_name, html_url, default_branch, private}' /tmp/repo.json
fi

echo "== files =="
push_file() {
  local path="$1"
  local rel="${path#$PROJECT_DIR/}"
  local b64 sha payload
  b64="$(base64 -w0 "$path")"
  sha="$(api "$API/repos/$OWNER/$REPO/contents/$rel" 2>/dev/null | jq -r '.sha // empty' || true)"
  if [ -n "$sha" ]; then
    payload="$(jq -n --arg m "Update $rel" --arg c "$b64" --arg s "$sha" '{message:$m, content:$c, sha:$s, branch:"main"}')"
  else
    payload="$(jq -n --arg m "Add $rel" --arg c "$b64" '{message:$m, content:$c, branch:"main"}')"
  fi
  out=$(api -X PUT "$API/repos/$OWNER/$REPO/contents/$rel" -d "$payload")
  if echo "$out" | jq -e '.content.sha' >/dev/null 2>&1; then
    echo "  ok  $rel"
  else
    echo "  !!  $rel -> $(echo "$out" | jq -r '.message // .' 2>/dev/null | head -1)"
  fi
}

while IFS= read -r -d '' file; do
  push_file "$file"
done < <(find "$PROJECT_DIR" -type f \
  -not -path "*/dist/*" -not -path "*/dist-preview/*" -not -path "*/.git/*" \
  -not -path "*/__pycache__/*" -not -name "*.pyc" -print0 | sort -z)

echo "== pages =="
pcode=$(curl -sS -o /tmp/pages.json -w '%{http_code}' "${AUTH[@]}" "$API/repos/$OWNER/$REPO/pages")
if [ "$pcode" = "404" ]; then
  api -X POST "$API/repos/$OWNER/$REPO/pages" -d '{"build_type":"workflow"}' | jq -c '{html_url, status, build_type, message}' 2>/dev/null || cat /tmp/pages.json
else
  api -X PUT "$API/repos/$OWNER/$REPO/pages" -d '{"build_type":"workflow"}' | jq -c '{html_url, status, build_type, message}' 2>/dev/null || cat /tmp/pages.json
fi

echo "== run the deploy workflow =="
api -X POST "$API/repos/$OWNER/$REPO/actions/workflows/deploy.yml/dispatches" -d '{"ref":"main"}' -o /tmp/dispatch.out -w 'dispatch http=%{http_code}\n' || true
cat /tmp/dispatch.out 2>/dev/null | head -3

echo "== waiting for the workflow =="
for i in $(seq 1 40); do
  sleep 10
  run=$(api "$API/repos/$OWNER/$REPO/actions/runs?per_page=1")
  status=$(echo "$run" | jq -r '.workflow_runs[0].status // "none"')
  concl=$(echo "$run" | jq -r '.workflow_runs[0].conclusion // "-"')
  echo "  [$i] $status / $concl"
  if [ "$status" = "completed" ]; then
    echo "$run" | jq -c '.workflow_runs[0] | {name, conclusion, html_url}'
    break
  fi
done

echo "== pages status =="
api "$API/repos/$OWNER/$REPO/pages" | jq -c '{html_url, status, build_type, cname}'

if [ "$REPO" = "$OWNER.github.io" ]; then
  SITE="https://$OWNER.github.io/"
else
  SITE="https://$OWNER.github.io/$REPO/"
fi
echo "== live check: $SITE =="
for i in $(seq 1 20); do
  sleep 8
  http=$(curl -s -o /tmp/site.html -w '%{http_code}' "$SITE")
  echo "  [$i] http=$http"
  if [ "$http" = "200" ]; then
    grep -o '<title>[^<]*</title>' /tmp/site.html | head -1
    break
  fi
done
