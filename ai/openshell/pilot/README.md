# OpenCode on the private OpenShell gateway

This is a separate server, not the production route. It uses the production
OpenCode image (1.19.4), a fresh `/sandbox` volume and local Ollama. No home
or ghq mounts, plugins from production, Kubernetes credentials or MCP tokens.
Only the OpenCode executable can POST to Ollama's chat endpoint. Prompts and
file context go to that service over in-cluster HTTP. This is not a per-model
quota. Treat anyone who can use the workspace as a user of the server.

## Attach to the running pilot

On mt-silver, [sign in](../../../docs/how-to-guides/openshell-cli-access.md)
with the `homelab-private` profile. For an expired login, open the documented
SSH callback tunnel and run `OPENSHELL_CALLBACK_PORT=18080 openshell gateway login homelab-private`
with `SSL_CERT_FILE` set as below. Check `whoami`, not just `status`.

```sh
export SSL_CERT_FILE="$HOME/.config/openshell/gateways/homelab-private/mtls/ca-bundle.crt"
export OPENSHELL_GATEWAY=homelab-private OPENSHELL_WORKSPACE=default
openshell whoami
openshell sandbox exec --no-login-shell --tty oc-local -- env TERM=xterm-256color HOME=/sandbox OPENCODE_DISABLE_MODELS_FETCH=true opencode attach http://127.0.0.1:4097 --dir /sandbox/project
```

Do not expose 4097: the server has no password. Exit the TUI to disconnect.
`openshell sandbox stop oc-local` preserves the volume; resume with
`openshell sandbox start oc-local`. Deletion can remove the volume.

## Create a fresh sandbox (skip for the running pilot)

From this directory with the intended gateway and workspace selected, use
OpenShell 0.1.10. These files are CLI inputs, not Kubernetes manifests. The
gateway owns the Sandbox CR, supervisor and workspace. Do not apply them with kubectl.

```sh
openshell policy lint local.yaml
openshell sandbox create --workspace "${OPENSHELL_WORKSPACE:?}" --name oc-local \
  --from registry.lajas.tech/opencode@sha256:391d1dd103119af9016ec65eec369b730d00649e4689864cad87e7328d8c74da \
  --no-auto-providers --policy local.yaml --cpu 1 --memory 2Gi --detach \
  --env 'OPENCODE_CONFIG_CONTENT={"enabled_providers":["local"],"model":"local/honcho-qwen35:9b-ctx8192","provider":{"local":{"npm":"@ai-sdk/openai-compatible","name":"Homelab Ollama","options":{"baseURL":"http://open-webui-ollama.open-webui.svc.cluster.local:11434/v1"},"models":{"honcho-qwen35:9b-ctx8192":{"name":"Qwen 3.5 9B"}}}}}' \
  -- sh -ec '
    test "$(id -u)" != 0
    test ! -e /var/run/secrets/kubernetes.io/serviceaccount/token
    test -z "${KUBERNETES_TOKEN-}${GH_TOKEN-}${OPENCODE_API_KEY-}${MCP_TMUX_API_KEY-}${WOODPECKER_TOKEN-}${OPENSHELL_OIDC_CLIENT_SECRET-}"
    umask 077
    export HOME=/sandbox XDG_CONFIG_HOME=/sandbox/.config XDG_DATA_HOME=/sandbox/.local/share XDG_STATE_HOME=/sandbox/.local/state XDG_CACHE_HOME=/sandbox/.cache OPENCODE_DISABLE_MODELS_FETCH=true OPENCODE_DISABLE_AUTOUPDATE=true
    mkdir -p /sandbox/project
    cd /sandbox/project
    exec opencode serve --hostname 127.0.0.1 --port 4097'
```

Wait for `/global/health` on loopback after Ready. Check `openshell policy get oc-local --full`
and `openshell sandbox provider list oc-local`. Ask for a one-line file in
`/sandbox/project`; verify the file and `ALLOWED POST` in `openshell logs oc-local --source sandbox`.
A direct curl to the same URL must be denied, as must Git and Kubernetes.

## Mac certificate login for the 1Password beta

Keep `homelab-private` for OIDC. The existing ingress terminates TLS; 1Password
needs a separate local registration with end-to-end TLS to the same gateway.
Use an SSH loopback forward to a loopback-only `kubectl -n openshell port-forward
--address=127.0.0.1 svc/openshell 17671:8080` on the bastion, not a public listener.

Keep the key on the Mac. Verify the request fingerprint, signature, exact subject
(CN `oc-mac-1password`, single OU `openshell_users@auth.lajas.tech`) and absence
of requested extensions before issuing a short-lived client-auth CertificateRequest
from `openshell/openshell-mac-client`. Signing is privileged: CN identifies the
user and OU conveys roles. Never grant agents issuance rights or use an operator
certificate. The gateway mounts only the public client CA, not its signing key.

Register `https://127.0.0.1:17671` as `homelab-mtls` using the verified server CA
from ConfigMap `openshell-backend-ca` (not the client CA), `tls.crt` and `tls.key`.
Check `openshell whoami -g homelab-mtls` for the expected user. The Mac beta
requests profiles in `default` even when the shell selects `oc-private`. A
membership denial can look like a gateway timeout. Do not grant access to a
shared workspace. Complete the isolation checks below first.

## First 1Password check (not enabled on the pilot)

**No credentials until the split is verified.** Changing the Job's workspace does
not revoke access. Workspace isolation is not a boundary against cluster or gateway
admins. Reduce existing agents' Kubernetes privileges before using production secrets.

1. With the OIDC admin, inventory memberships, providers and sandboxes first. Create
   `automation` if missing and reproduce the reviewed, credential-free `hermes-task`
   template there. Grant the reconciler's verified OIDC subject `user` there only;
   remove its `default` membership. Verify both member lists, then as the reconciler
   confirm template access in `automation` and explicit non-membership in `default`.
   Stop on unexpected principals, providers or workloads. Leave old volumes intact.
2. Reserve `default` for the 1Password pilot only after those checks. Remove any
   old Mac membership in `oc-private`. Use the OIDC admin to lint and import the
   profile: `openshell profile lint -f gitea.yaml --workspace default` then
   `openshell profile import -f gitea.yaml --workspace default`. For provisioning,
   grant `oc-mac-1password` temporary **workspace** admin in `default` only; verify
   its profile access and denial in `automation`. Never grant platform admin.
   The profile admits only curl and GET `/api/v1/user` on `git.lajas.tech:443`.
3. In [1Password](https://www.1password.dev/environments/nvidia-openshell), enable
   **Provision OpenShell providers**. Use a dedicated Environment containing only
   `GITEA_TOKEN` (a disposable Gitea PAT scoped to `read:user`). Choose existing profile
   `gitea-check`, provider `oc-check`, shortest practical TTL, no writes. Confirm
   the gateway, workspace, secret and endpoint before approving. The desktop
   app may not inherit shell variables: if you cannot verify the target or see
   the scoped profile, stop. Never paste a key or use `--env`.
4. Verify and attach for a new process. The single quotes keep expansion inside
   the sandbox; print only the HTTP status, never headers or the response body.

```sh
openshell provider list --workspace default
openshell sandbox provider attach --workspace default --wait oc-local oc-check
openshell policy get --workspace default oc-local --full
```

Check the effective policy before using the placeholder:

```sh
openshell sandbox exec --workspace default --no-login-shell oc-local -- sh -ec '
  test -n "${GITEA_TOKEN:-}"
  curl -sS -o /dev/null -w "%{http_code}\\n" -H "Authorization: token $GITEA_TOKEN" https://git.lajas.tech/api/v1/user'
```

Expect 200, then no authenticated response after expiry. Check that a different
path is denied. Detach with `openshell sandbox provider detach --workspace default --wait oc-local oc-check`
and revoke the disposable token. Remove temporary Mac membership and verify denial;
deleting a CertificateRequest does not revoke the leaf. Existing processes do not acquire new environment
variables on attach. For real integrations, attach at creation with `--provider`
or restart the server and verify. Human TTL approval is not unattended renewal.
