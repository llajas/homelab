# Evaluation only — do not merge or deploy

This candidate is an unsupported direct 23.9.1 → 26.7.3 jump. NVIDIA supports upgrades only within a major release or to the next major release. Fedora 39, GeForce RTX 2060, and host driver 560.35.05 are not qualified by the published support matrix. No deployment is authorized by this draft.

Chart source: NVIDIA OCI `oci://nvcr.io/nvidia/cloud-native-charts/gpu-operator:v26.7.3`, manifest digest `sha256:d7bb78e2e1b785aa715801fc60f1f47a5701512761fa027be3bd3f79376123db`. The vendored CRDs have an Argo sync-wave annotation (-10); operator Helm CRD upgrade hook is disabled, so Argo applies all rendered CRDs before the policy and workloads. This ordering is a proposal, not cluster-tested. Server-side apply conflicts, discovery timing, CRD stored-version compatibility, NFD hooks, pruning, and operator generated operands require testing.

Driver installation remains disabled. CDI remains disabled; NRI remains disabled. Device plugin envvar strategy and nvidia runtime class are retained. Toolkit configuration and socket target K3s paths. `RUNTIME_CONFIG_SOURCE=file` avoids a containerd 2.3 config-dump version mismatch, but the actual K3s generated config and restart behavior are unverified. The toolkit is privileged and changes host runtime files; it may disrupt the node even though driver installation is disabled.

The old exporter collector file is omitted in favor of the new default. NVIDIA 26.7.3 changes DCGM metric names, units and driver label; dashboards and alerts require migration. NFD, GFD, plugin and other operands change; render equivalence is not runtime equivalence.

Before any potential deployment: obtain explicit approval; establish a supported upgrade/migration decision; test on an equivalent isolated K3s host; back up host runtime files and policy/CRDs and capture image digests; rehearse CRD ordering, rollback and GitOps self-heal behavior. Reverting Git does not undo toolkit host changes or ensure safe CRD downgrade, and auto-pruning can delete newly introduced CRDs/custom resources.

Tests (requires Helm and PyYAML): `helm lint system/gpu-operator --kube-version 1.36.6`; `python system/gpu-operator/test/validate-render.py system/gpu-operator`.

References: https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/26.7/platform-support.html ; https://docs.nvidia.com/datacenter/cloud-native/gpu-operator/26.7/release-notes.html ; https://docs.nvidia.com/aicr/v1.3.0/integrator-guide/nvke-gb-200-setup ; https://argo-cd.readthedocs.io/en/stable/user-guide/helm/ .
