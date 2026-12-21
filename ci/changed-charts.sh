#!/bin/sh
# CI_PIPELINE_FILES is Woodpecker's JSON array of all paths in the PR.
set -eu
: "${CI_PIPELINE_FILES:?missing PR change list; check the Woodpecker file limit}"
yq -en 'strenv(CI_PIPELINE_FILES) | from_json | (tag == "!!seq" and length > 0 and all_c(tag == "!!str"))' >/dev/null
charts=$(yq -rn 'strenv(CI_PIPELINE_FILES) | from_json | map(select(test("^(ai|apps|bootstrap|platform|system)/[a-z0-9-]+/|^charts/(obsidian|external-dns-unifi)/")) | split("/") | .[0]+"/"+.[1]) | unique | .[]')
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for chart in $charts; do
  if [ ! -f "$chart/Chart.yaml" ]; then
    echo "Not a chart or removed: $chart"
    continue
  fi
  echo "Checking $chart"
  release=${chart##*/}
  dir="$work/$chart"
  mkdir -p "$dir"
  cp -R "$chart/." "$dir/"
  deps=$(helm dependency list "$dir")
  case "$deps" in
    *'wrong version'*) echo "Update vendored dependencies in $chart" >&2; exit 1 ;;
    *missing*)
      repos=$(yq -r '.dependencies[] | .repository | select(test("^https://"))' "$dir/Chart.yaml")
      for repo in $repos; do
        key=$(printf %s "$repo" | sha256sum)
        helm repo add "${key%% *}" "$repo"
      done
      helm dependency build --skip-refresh "$dir"
      ;;
  esac
  helm lint "$dir" --namespace "$release"
  helm template "$release" "$dir" --namespace "$release" --include-crds > "$work/render"
  if [ "$chart" = platform/external-secrets ]; then
    git grep -El "(^|[[:space:]{,])apiVersion[[:space:]]*:[[:space:]]*['\"]?external-secrets\.io/v1beta1['\"]?([[:space:],}]|$)" -- ai apps bootstrap charts platform system > "$work/beta" || [ "$?" = 1 ]
    if [ -s "$work/beta" ]; then
      yq -e 'select(.kind=="CustomResourceDefinition" and .metadata.name=="externalsecrets.external-secrets.io") | .spec.versions[] | select(.name=="v1beta1" and .served==true) | .name' "$work/render" >/dev/null || {
        echo 'Migrate external-secrets.io/v1beta1 references before dropping the API:' >&2
        cat "$work/beta" >&2
        exit 1
      }
    fi
  fi
done
