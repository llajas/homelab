#!/bin/bash
set -euo pipefail
here=$PWD
t=$(mktemp -d)
trap "rm -rf -- $t" EXIT
cd "$t"
echo old > bundle
echo new > candidate
reload(){ cp bundle served; }
check(){ cmp -s "$1" served; }
if [[ -f $here/deploy ]]; then source "$here/deploy"; else publish(){ :; }; fi
publish candidate bundle
cmp candidate bundle && cmp candidate served || exit 1
rm served
publish candidate bundle
test ! -e served
echo next > candidate
reload(){ cp bundle served; if [[ ! -e failed ]]; then touch failed; return 1; fi; }
if publish candidate bundle; then exit 1; fi
grep -qx new bundle && cmp served bundle && test -f failed || exit 1
echo rollback-ok
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout privkey.pem -out fullchain.pem -days 60 -subj /CN=a.test -addext subjectAltName=DNS:a.test,DNS:b.test 2>/dev/null
export SSL_CERT_FILE=$PWD/fullchain.pem
validate(){ :; }
source "$here/deploy"
validate a.test b.test
if validate a.test absent.test; then echo accepted-missing-name; exit 1; fi
openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out privkey.pem
if validate a.test; then echo accepted-wrong-key; exit 1; fi
echo validation-ok
echo "    ssl_ecdh_curve secp384r1;" > nginx.conf
if [[ -f $here/curves ]]; then source "$here/curves"; else adjust(){ :; }; fi
adjust nginx.conf
grep -q "secp384r1:X25519;" nginx.conf
cp nginx.conf once
adjust nginx.conf
cmp nginx.conf once
echo "    ssl_ecdh_curve auto;" > nginx.conf
adjust nginx.conf
grep -qx "    ssl_ecdh_curve auto;" nginx.conf
echo curves-ok
