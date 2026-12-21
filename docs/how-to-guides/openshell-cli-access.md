# Connect to the private OpenShell gateway from a headless host

The OpenShell CLI runs on the headless CloudKey, which has the cluster
kubeconfig. Its stable endpoint is reachable only through the private Cilium
Gateway VIP and Pi-hole DNS. No WAN port-forward, public DNS record, Cloudflare
tunnel, or ExternalDNS annotation on the private HTTPRoute is used.

The CLI binary is managed by the dotfiles `.chezmoiexternal.yaml`. OIDC login
state is per-user state on the CloudKey and is intentionally not installed by
Ansible or dotfiles.

## Prerequisites

- The OpenShell Argo CD application is synced and its StatefulSet is ready.
- The CloudKey has `kubectl`, the cluster kubeconfig, and `openshell` installed.
- Pi-hole private DNS resolves `openshell.lajas.tech` to the dedicated Cilium
  Gateway's private VIP.
- The trusted identity-repository apply created the confidential
  `openshell-broker` client and allowed Keycloak's exact callback URI.
- The Mac browser trusts the private Gateway CA so it can reach Keycloak over
  HTTPS.
- Your Kanidm account belongs to `openshell_users`; use `openshell_admins` only
  if you need administrator privileges.
- SSH access from the Mac to the CloudKey works using your normal SSH alias.

## Check private DNS and open the login callback tunnel

On the **CloudKey**, verify that private DNS resolves the hostname:

```bash
getent hosts openshell.lajas.tech
```

The Pi-hole ExternalDNS controllers publish the HTTPRoute hostname to the
Gateway's private Cilium address. The IP is allocated from the Cilium pool; do
not hardcode it. If the name does not resolve, check that the CloudKey uses a
Pi-hole resolver and allow the ExternalDNS sync to complete. Do not add a public
DNS record.

The only SSH forward needed is for the headless OIDC callback. On the **Mac**,
open a terminal and keep this forward running during login. Replace `<cloudkey>`
with your existing SSH alias or `user@host` (including any normal bastion
configuration):

```bash
ssh -N -o ExitOnForwardFailure=yes \
  -L 18080:127.0.0.1:18080 <cloudkey>
```

This forwards the Mac's `127.0.0.1:18080` to the CloudKey's loopback callback
listener. There is no Kubernetes Service port-forward.

## Register and sign in

On the **CloudKey**, verify the CLI is available:

```bash
openshell --version
```

Retrieve only the private Gateway's public root certificate; never copy its
private key into a workstation or repository. The Secret is in namespace
`openshell`. For the Mac browser to trust the Keycloak page, copy the public CA
certificate to the Mac and add it to the login keychain:

On the **CloudKey**:

```bash
kubectl -n openshell get secret openshell-gateway-ca \
  -o jsonpath='{.data.tls\.crt}' | base64 -d \
  > /tmp/openshell-gateway-ca.crt
```

On the **Mac** (replace `<cloudkey>` with the SSH alias):

```bash
scp <cloudkey>:/tmp/openshell-gateway-ca.crt ~/Downloads/openshell-gateway-ca.crt
security add-trusted-cert -d -r trustRoot \
  -k ~/Library/Keychains/login.keychain-db \
  ~/Downloads/openshell-gateway-ca.crt
```

The root can rotate, so fetch it again during setup rather than storing it in
dotfiles or Git. The CLI also needs the CA in its gateway profile:

```bash
mkdir -p ~/.config/openshell/gateways/homelab-private/mtls
kubectl -n openshell get secret openshell-gateway-ca \
  -o jsonpath='{.data.tls\.crt}' | base64 -d \
  > ~/.config/openshell/gateways/homelab-private/mtls/ca.crt
system_ca_bundle="$(python3 -c 'import ssl; print(ssl.get_default_verify_paths().cafile or "")')"
test -r "$system_ca_bundle"
cat "$system_ca_bundle" \
  ~/.config/openshell/gateways/homelab-private/mtls/ca.crt \
  > ~/.config/openshell/gateways/homelab-private/mtls/ca-bundle.crt
```

Register the private hostname under a new gateway name. This leaves the old
`homelab` port-forward profile and its CA file untouched:

```bash
SSL_CERT_FILE="$HOME/.config/openshell/gateways/homelab-private/mtls/ca-bundle.crt" \
  OPENSHELL_CALLBACK_PORT=18080 openshell gateway add https://openshell.lajas.tech \
  --name homelab-private \
  --oidc-issuer https://keycloak.lajas.tech/realms/openshell \
  --oidc-client-id openshell-cli \
  --oidc-audience openshell-cli \
  --oidc-scopes groups
```

When the headless CLI cannot launch a browser, it prints an authorization URL.
Open that URL in the **Mac's** browser, sign in through Keycloak, and complete
Kanidm authentication when prompted. The browser's
redirect to `127.0.0.1:18080/callback` travels through SSH to the CloudKey's CLI
listener. Keep the SSH forward and CLI command running until login completes.
No Kubernetes port-forward is involved; ordinary commands use the stable
hostname.

For later browser logins, open the same SSH callback tunnel and run:

```bash
SSL_CERT_FILE="$HOME/.config/openshell/gateways/homelab-private/mtls/ca-bundle.crt" \
  OPENSHELL_CALLBACK_PORT=18080 openshell gateway login homelab-private
```

Use the same callback port for every login. The port `18080` is the redirect
allowed by the Keycloak realm's OpenShell client; do not change it
independently. Set `SSL_CERT_FILE` for other OpenShell commands too if they
refresh the OIDC session. The profile CA file by itself configures gRPC trust,
not HTTPS trust for discovery and token requests to Keycloak.

## Verify access

On the CloudKey, check gateway reachability and authentication, then inspect the
roles Keycloak mapped from Kanidm:

```bash
openshell status
openshell whoami
```

For `llajas`, `whoami` should include
`openshell_admins@auth.lajas.tech`. `Scopes` may be empty because the gateway's
`scopes_claim` is intentionally empty. If status reports
`Authenticated (OIDC; authorization denied)` and roles are empty, inspect only
the relevant groups claim from the local access token; never print or share the
token itself:

```bash
python3 - <<'PY'
import base64
import json
from pathlib import Path

token_path = Path("~/.config/openshell/gateways/homelab-private/oidc_token.json").expanduser()
token = json.loads(token_path.read_text())["access_token"]
payload = token.split(".")[1]
payload += "=" * (-len(payload) % 4)
claims = json.loads(base64.urlsafe_b64decode(payload))
groups = claims.get("groups", [])
print(json.dumps({
    "groups_claim_present": "groups" in claims,
    "llajas_admin_role_present": isinstance(groups, list) and "openshell_admins@auth.lajas.tech" in groups,
    "llajas_user_role_present": isinstance(groups, list) and "openshell_users@auth.lajas.tech" in groups,
    "scope": claims.get("scope", "<missing>"),
}, indent=2))
PY
```

Share only the printed summary. The identity repository declares `llajas` as the
sole `openshell_admins` member. If the claim is missing or does not include the
expected role SPN, check the applied Kanidm group membership and the Keycloak
broker mappers, then log in again for a fresh token. If login times out,
ensure the SSH callback tunnel is active and port `18080` is available on both
machines.

## Verify Gateway-to-OpenShell backend TLS

OpenShell's Helm chart Service remains `ClusterIP` on port `8080`. Cilium 1.20.5
does not apply `BackendTLSPolicy` to GRPCRoute backends, so the private Gateway
uses an HTTPRoute to carry the same gRPC HTTP/2 traffic through the
`openshell-http2` alias Service. The alias selects the OpenShell pods and sets
`appProtocol: kubernetes.io/h2c`; `BackendTLSPolicy/openshell-http2` applies TLS
origination using the chart-generated `openshell-backend-ca` ConfigMap and the
certificate hostname `openshell.openshell.svc.cluster.local`.

After the Gateway API application is synced, verify the alias endpoints and the
route-specific status conditions:

```bash
kubectl -n openshell get endpoints openshell-http2
kubectl -n openshell get httproute openshell -o yaml
kubectl -n openshell get backendtlspolicy openshell-http2 -o yaml
```

The HTTPRoute and alias policy must report `Accepted=True` and `ResolvedRefs=True`.
The chart may still render its original policy for the `openshell` Service so its
cert-generation job keeps maintaining the backend CA; use the `openshell-http2`
policy status to validate the active Gateway backend.

The public Gateway SSH listener remains removed. Gitea SSH is provided by its
separate LoadBalancer Service; after a Gateway API sync, verify it from a client
with a configured Gitea key:

```bash
ssh -T -o BatchMode=yes -o ConnectTimeout=5 git@git.lajas.tech
```

The command should print Gitea's SSH greeting. Do not restore the public
Gateway's port-22 listener; the current sync window protects that ingress fix.
