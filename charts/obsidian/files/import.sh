#!/bin/sh
# Single read-only import, not a reconciliation loop. Never overwrite a hosted note.
set -eu
umask 077
profile=${2:-/config}
if [ -f "$profile/.imported" ]; then
  test -d "$profile/Vault"
  exit 0
fi
work=$(mktemp -d)
stage=$(mktemp -d "$profile/.incoming.XXXXXXXX")
trap 'rm -rf -- "$work" "$stage"' EXIT
if [ "$#" -eq 2 ]; then
  remote=$1  # offline integration test
else
  repo=$(cat /git/repository)
  case $repo in ''|*[!A-Za-z0-9_/-]*) exit 1;; esac
  printf '%s' "$repo" | grep -Eq '^[A-Za-z0-9_-]+/[A-Za-z0-9_-]+$'
  remote="ssh://git@gitea-ssh.gitea.svc.cluster.local:22/$repo.git"
  cp /git/privateKey "$work/key"
  chmod 600 "$work/key"
  export GIT_SSH_COMMAND="ssh -F /dev/null -o IdentitiesOnly=yes -i $work/key -o BatchMode=yes -o UserKnownHostsFile=/git/knownHosts -o StrictHostKeyChecking=yes"
fi
git init -q "$work/src"
git -C "$work/src" fetch -q --no-tags --depth=1 "$remote" refs/heads/main
git -C "$work/src" ls-tree -r FETCH_HEAD > "$work/tree"
if grep -qv '^100[67][45][45] blob ' "$work/tree"; then
  echo 'Not importing links or submodules' >&2
  exit 1
fi
git -C "$work/src" read-tree FETCH_HEAD
git -C "$work/src" ls-files -z -- . ':(exclude,glob).*' ':(exclude,glob).*/**' > "$work/list"
git -C "$work/src" checkout-index --prefix="$stage/" -z --stdin < "$work/list"
test ! -e "$stage/.obsidian"
if [ -d "$profile/Vault" ]; then
  # Kubelet can leave an empty mount point after the pilot.
  rmdir "$profile/Vault/.obsidian" 2>/dev/null || true
  rmdir "$profile/Vault" || { echo 'Existing notes: refusing import' >&2; exit 1; }
fi
test ! -e "$profile/Vault"
mv "$stage" "$profile/Vault"
git -C "$work/src" rev-parse FETCH_HEAD > "$profile/.imported"
