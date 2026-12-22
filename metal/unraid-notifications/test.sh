#!/bin/sh
set -eu
cd "$(dirname "$0")"
agent() {
  EVENT='Unraid Status' TIMESTAMP=1700000000 IMPORTANCE="$1" SUBJECT="$2" \
    CONTENT='@everyone SECRET' LINK='https://private.invalid' DESCRIPTION='SECRET' bash Keep.sh --fixture
}
report='Notice [NAS] - array health report'
good=$(agent normal "$report [PASS]")
bad=$(agent alert "$report [FAIL]")
warn=$(agent warning "$report [FAIL]")
other=$(agent warning '@everyone SECRET')
notice=$(agent normal '@everyone SECRET')
if agent normal "$report [FAIL]" >/dev/null 2>&1; then exit 1; fi
if agent bogus unknown >/dev/null 2>&1; then exit 1; fi
printf '[%s,%s,%s,%s,%s]' "$good" "$bad" "$warn" "$other" "$notice" | yq -e '
  ((.[] | .labels.host) == "unraid") and
  (.[0].status=="resolved" and .[0].severity=="info") and
  (.[1].status=="firing" and .[1].severity=="critical") and
  (.[2].status=="firing" and .[2].severity=="warning") and
  (.[0].fingerprint==.[1].fingerprint and .[1].fingerprint==.[2].fingerprint) and
  (.[3].fingerprint!=.[0].fingerprint and .[3].fingerprint!=.[4].fingerprint) and
  (.[4].status=="resolved" and .[3].status=="firing")' >/dev/null
case "$good$bad$warn$other$notice" in *SECRET*|*everyone*|*private.invalid*) exit 1;; esac
echo 'Unraid notification fixtures passed'
