#!/bin/sh
# One manual checkout, only after verifying the owner's override. Never push here.
set -eu
umask 077
here=$(dirname "$0")
test ! -e .git && test ! -L .git || exit 1
for entry in .[!.]* ..?* *; do
  test ! -L "$entry" || exit 1
  test -e "$entry" || continue
  case "$entry" in
    .obsidian-hosted) test -d "$entry" ;;
    .obsidian) test -d "$entry"; test -z "$(ls -A .obsidian)" ;;
    'Hermes Test.md') test -f "$entry" ;;
    *) echo 'Unexpected local content; reconcile first' >&2; exit 1 ;;
  esac
done
if [ "$#" = 1 ]; then
  test -d "$1"  # local fixture
  remote=$1
else
  test "$PWD" = /config/Vault
  repo=$(cat /identity/repository)
  case $repo in ''|*[!A-Za-z0-9_/-]*) exit 1;; esac
  printf '%s' "$repo" | grep -Eq '^[A-Za-z0-9_-]+/[A-Za-z0-9_-]+$'
  remote="ssh://git@gitea-ssh.gitea.svc.cluster.local:2222/$repo.git"
fi
git init -q -b main
git config user.name 'Hosted Obsidian'
git config user.email obsidian@localhost.invalid
git config merge.ff only
git config core.sshCommand 'ssh -F /dev/null -o BatchMode=yes -o IdentitiesOnly=yes -i /identity/privateKey -o StrictHostKeyChecking=yes -o GlobalKnownHostsFile=/dev/null -o UserKnownHostsFile=/identity/knownHosts'
git config branch.main.mergeOptions --no-overwrite-ignore
hooks="$PWD/.git/hooks"
git config --local core.hooksPath "$hooks"
for hook in pre-commit pre-push reference-transaction; do
  cp "$here/guard.sh" "$hooks/$hook"
  chmod 700 "$hooks/$hook"
  test "$(git rev-parse --git-path "hooks/$hook")" = "$hooks/$hook"
  test -x "$hooks/$hook"
done
printf '%s\n' '/.obsidian-hosted' '/.trash' '/Hermes Test.md' >> .git/info/exclude
# A tracked .gitignore can override info/exclude. Fail even an explicit git add -f.
printf '%s\n' '/.obsidian-hosted/** filter=hosted' >> .git/info/attributes
git config filter.hosted.clean false
git config filter.hosted.required true
git sparse-checkout set --no-cone '/*' '!/.obsidian'
git remote add --no-tags -t main origin "$remote"
git fetch -q origin
git checkout -q --no-overwrite-ignore -b main --track origin/main
# Retain skip-worktree for the initial settings, not sparse merge semantics.
git config --worktree core.sparseCheckout false
