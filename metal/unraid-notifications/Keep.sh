#!/bin/bash
# Dynamix runs each agent under bash with these environment variables, not argv.
set -euo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
fail() { logger -t keep-unraid 'Native notification was NOT accepted by Keep'; exit 1; }
trap fail ERR
[[ $# == 0 || ( $# == 1 && $1 == --fixture ) ]] || exit 2
case ${IMPORTANCE-} in
  alert)   status=firing; severity=critical; name=UnraidAlert;;
  warning) status=firing; severity=warning; name=UnraidWarning;;
  normal)  status=resolved; severity=info; name=UnraidNotice;;
  *) exit 2;;
esac
[[ ${TIMESTAMP-} =~ ^[0-9]{10}$ && -n ${EVENT-} && -n ${SUBJECT-} ]] || exit 2
if [[ $EVENT == 'Unraid Status' && $SUBJECT =~ ^Notice\ \[[^]]+\]\ -\ array\ health\ report\ \[(PASS|FAIL)\]$ ]]; then
  case ${BASH_REMATCH[1]}:$IMPORTANCE in PASS:normal|FAIL:alert|FAIL:warning) ;; *) exit 2;; esac
  name=UnraidArrayHealth
  id=array
else
  # Never let a routine notice clear an unrelated failure. Other events need manual review.
  hash=$(printf '%s\0%s\0%s' "$name" "$EVENT" "$SUBJECT" | sha256sum)
  id=${hash:0:32}
  [[ $id =~ ^[a-f0-9]{32}$ ]] || exit 2
fi
# Only enums, a digest and an integer cross the boundary. No disk serials, URLs or free text.
body=$(printf '{"name":"%s","source":["unraid"],"status":"%s","severity":"%s","fingerprint":"unraid-%s","labels":{"host":"unraid","alertname":"%s","reported":"%s"}}' "$name" "$status" "$severity" "$id" "$name" "$TIMESTAMP")
if [[ ${1-} == --fixture ]]; then printf '%s\n' "$body"; exit 0; fi
key=/run/keep-unraid/password
[[ ! -L $key && -f $key && $(stat -c %u:%a "$key") == 0:600 ]] || fail
secret=$(<"$key")
[[ $secret =~ ^[a-zA-Z0-9_-]{32,128}$ ]] || fail
code=$(printf 'X-API-KEY: %s\n' "$secret" | curl -q -s --noproxy '*' --connect-timeout 2 --max-time 5 \
  -H @- -H 'Content-Type: application/json' --data-binary "$body" -o /dev/null -w '%{http_code}' \
  https://keep.lajas.tech/backend/alerts/event) || fail
[[ $code == 202 ]] || fail
