#!/bin/bash
# Installed as three native Git hooks. Inspect trees only; never update the vault.
set -euo pipefail
check_tree() {
  reserved=$(git ls-tree --name-only "$1" -- .obsidian-hosted .trash 'Hermes Test.md')
  test -z "$reserved" || exit 1
  git ls-tree -r "$1" | awk '$1 != "100644" && $1 != "100755" {bad=1} END {exit bad}'
}

case ${0##*/} in
  reference-transaction)
    test "$1" = prepared || exit 0
    while read -r old new ref; do
      test "$ref" = refs/remotes/origin/main || continue
      check_tree "$new"
      if git rev-parse --verify -q HEAD >/dev/null; then
        # Never materialize new settings or clear the initial skip-worktree bits.
        git diff --quiet HEAD "$new" -- .obsidian
        git diff --no-renames --diff-filter=A --name-only -z HEAD "$new" -- |
          while IFS= read -r -d '' path; do
            [[ ! -e $path && ! -L $path ]] || exit 1
            while [[ $path == */* ]]; do
              path=${path%/*}
              [[ ! -L $path && ( ! -e $path || -d $path ) ]] || exit 1
            done
          done
      fi
    done ;;
  pre-commit)
    # Do not commit-all after a refused fast-forward.
    git merge-base --is-ancestor origin/main HEAD
    git diff --cached --quiet -- .obsidian
    staged=$(git write-tree)
    check_tree "$staged" ;;
  pre-push)
    while read -r src new dst old; do
      test "$src" = refs/heads/main && test "$dst" = refs/heads/main || exit 1
      git merge-base --is-ancestor "$old" "$new"
      commits=$(git rev-list "$old..$new")
      for commit in $commits; do
        git diff --quiet "$old" "$commit" -- .obsidian
        check_tree "$commit"
      done
    done ;;
esac
