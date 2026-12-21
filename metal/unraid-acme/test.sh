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
