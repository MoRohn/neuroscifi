#!/bin/bash
# Console HTTP boundary probes (evidence D). Usage: console_http.sh <url-file>
U=$(cat "$1"); P=$(echo "$U" | sed -E 's#http://127.0.0.1:([0-9]+)/.*#\1#'); T=$(echo "$U" | sed 's/.*token=//')
B=http://127.0.0.1:$P
c(){ printf '%-60s ' "$1"; shift; curl -s -o /dev/null -w '%{http_code}\n' "$@"; }
c "no token GET /api/web" $B/api/web
c "token GET /api/web" -H "Authorization: Bearer $T" $B/api/web
c "token in query string" "$B/api/web?token=$T"
c "rebinding Host evil.example" -H "Host: evil.example:$P" -H "Authorization: Bearer $T" $B/api/web
c "Host 127.0.0.1 without port" -H "Host: 127.0.0.1" -H "Authorization: Bearer $T" $B/api/web
c "Host [::1]" -H "Host: [::1]:$P" -H "Authorization: Bearer $T" $B/api/web
c "Origin evil" -H "Origin: http://evil.example" -H "Authorization: Bearer $T" $B/api/web
c "Origin null" -H "Origin: null" -H "Authorization: Bearer $T" $B/api/web
c "Origin localhost (other spelling)" -H "Origin: http://localhost:$P" -H "Authorization: Bearer $T" $B/api/web
c "CORS preflight OPTIONS" -X OPTIONS -H "Origin: http://evil.example" -H "Access-Control-Request-Method: POST" $B/api/web
c "simple-form POST no token (CSRF)" -X POST -H "Content-Type: text/plain" --data '{"objective":"x"}' $B/api/web/tasks
c "path traversal static /../" --path-as-is "$B/../../etc/passwd"
c "path traversal %2e%2e" "$B/%2e%2e/%2e%2e/etc/passwd"
c "artifact content traversal" -H "Authorization: Bearer $T" "$B/api/artifacts/artifact-..%2f..%2fetc/content"
c "oversize body 50MB claim" -X POST -H "Authorization: Bearer $T" -H "Content-Type: application/json" -H "Content-Length: 52428800" --max-time 3 $B/api/web/tasks
c "bad content-length" -X POST -H "Authorization: Bearer $T" -H "Content-Length: -5" $B/api/web/tasks
echo "--- headers of / ---"; curl -s -D - -o /dev/null $B/ | tr -d '\r' | grep -i -E "content-security|referrer|x-content|cache|frame|permissions|cross-origin|server"
echo "--- headers of api error ---"; curl -s -D - $B/api/nothing | tr -d '\r' | grep -i -E "content-security|content-type|^\{"
echo "--- index.html scripts inline? ---"; curl -s $B/ | grep -c "<script>" ; curl -s $B/ | grep -o '<script[^>]*>' | head
