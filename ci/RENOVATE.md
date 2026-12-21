# Dependency PRs

Renovate groups minor/patch Helm changes in top-level `apps` and `ai` chart files by workload. Infrastructure, CI and other packages no longer share an omnibus PR. Existing telemetry automation, portal hold and separate Plex candidate/fork rules still apply. Do not merge the old `all-minor-patch` branch. Let the scheduled bot reconcile it after merge. Keep the usual PR limits; use the dependency dashboard to prioritize queued items.

Run from a clean checkout with Helm 3 and Mike Farah yq 4:

```sh
CI_PIPELINE_FILES='["system/kured/Chart.yaml"]' sh ci/changed-charts.sh
renovate-config-validator --strict --no-global renovate.json5
```

Woodpecker runs the same check for changed stack charts and `charts/obsidian`, using the deploying parent and chart defaults. It checks vendored versions before building missing dependencies in a temporary copy. It does not test every ApplicationSet override, verify live migrations or qualify images. Keep specialized tests and rollout gates. For External Secrets, migrate beta clients and stored versions before dropping the API; the CI check covers explicit repo references, not cluster state.

On bot configuration changes CI also validates the global config extracted from Helm values. The two internal HTTPS origins belong in the trusted CronJob config, not repository policy. For a credential-free NVIDIA lookup in a disposable checkout, use the deployed Renovate image:

```sh
LOG_LEVEL=debug renovate --platform=local --dry-run=lookup --include-paths=system/gpu-operator/values.yaml,system/gpu-operator/test/validate-render.py
python3 -I system/gpu-operator/test/validate-render.py system/gpu-operator
```

When a Toolkit update exists, expect both `nvcr.io/nvidia/k8s/container-toolkit` pins on one branch. The regex manager mirrors `config:recommended` exclusions except for `test/validate-render.py`; only the GPU validator matches the rule. Woodpecker runs the second command (requires PyYAML) on GPU chart, Renovate policy or workflow changes. If the pins differ, fix the missing edit in the same PR; do not relax the assertion.

Check for `nvcr.io/nvidia/` lookups, not bare Docker Hub names. The operator assembles some tags with an OS suffix; a successful lookup does not approve an operand version. Review the next scheduled run and dashboard for lookup/migration warnings and branch names. To roll back, revert the policy PR through review, then check the synced CronJob config and next run. Reverting does not undo separately merged upgrades.
