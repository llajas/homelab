# Decision records

These are the records of design decisions for future reference in order to understand why things are the way they are.
They are not permanent, we can change them in the future if better alternatives become available.

## Keep OpenShell on a private gRPC Gateway hostname

**Context**

The OpenShell gateway is a private `ClusterIP` Service. The CLI runs on the
headless CloudKey, which has the cluster kubeconfig, while the interactive OIDC
browser runs on a Mac. The client needs a stable gRPC endpoint, but this access
must remain private and must not use the Cloudflare Tunnel or expose the shared
public Gateway.

The existing Cilium Gateway VIP is private and is routed within the homelab.
Cloudflare Tunnel's public hostname path is not used for this gRPC endpoint.
Moving the kubeconfig to the Mac or automating login in Ansible/chezmoi would
move cluster credentials or per-user OIDC state to another provisioning flow.

**Decision**

Keep the Service as `ClusterIP` and route only the OpenShell gRPC hostname
through a dedicated Cilium Gateway with a private VIP. An `HTTPRoute` in the
`openshell` namespace carries the gRPC HTTP/2 requests through an alias Service
to OpenShell. Pi-hole ExternalDNS watches `gateway-httproute` and publishes the
route hostname to private DNS from the Gateway's private address; the route has
no ExternalDNS annotation, and the Cloudflare ExternalDNS instance cannot see
the private Gateway because it lacks the public Gateway label.

Terminate client TLS at the dedicated Gateway with a cert-manager-managed
private CA, then re-encrypt to OpenShell using `BackendTLSPolicy` and the
OpenShell chart's existing backend CA. The local alias Service uses
`appProtocol: kubernetes.io/h2c` so Cilium selects HTTP/2 upstream; the policy
adds TLS origination and validates the chart-generated backend certificate.
Cilium 1.20.5 does not apply BackendTLSPolicy settings to GRPCRoute backends, so
the chart's GRPCRoute is disabled and this HTTPRoute handles gRPC transparently.
The same private Gateway serves the Keycloak broker UI, which the Mac browser
reaches through Pi-hole DNS. Keep the root CA private key in Kubernetes, not Git;
CLI and browser clients trust only the public CA certificate. Keycloak brokers
Kanidm authentication and maps only the `openshell_admins` and
`openshell_users` memberships into OpenShell's `groups` claim. The upstream
confidential client and callback are managed by Terraform in the private
identity repository.

The public Gateway's SSH listener is intentionally absent: Gitea SSH uses its
separate LoadBalancer Service. Keep the source manifest aligned with this live
state so a later Gateway sync cannot reintroduce the port-22 ingress conflict.

**Consequences**

- No WAN port-forward, Cloudflare tunnel, or public DNS record is created. The
  private hostname resolves only for clients using Pi-hole DNS and able to route
  to the homelab LAN/VPN.
- The CLI runs on the CloudKey and uses `https://openshell.lajas.tech`; no
  Kubernetes Service port-forward is needed. During headless Authorization Code
  + PKCE login only, an SSH local forward carries the Mac browser's
  `127.0.0.1:18080` callback to the CloudKey.
- OIDC tokens remain per-user state on the CloudKey and are never provisioned by
  Ansible or chezmoi.
- The private CA must be trusted by the Mac browser for Keycloak sign-in; it is
  separate from OpenShell's internal backend CA.
- The private CA root must be backed up securely. Replacing it requires updating
  the CA trust file on each CLI host.
- The exact commands, TLS checks, and recovery steps are in the
  [OpenShell CLI access how-to](../../how-to-guides/openshell-cli-access.md).

??? Template

    ## Description of the the change

    **Context**

    CHANGEME

    **Decision**

    CHANGEME

    **Consequences**

    - CHANGEME

## Split ClusterPlex Gateway and direct Plex services

**Context**

Plex needs two different access paths with different networking tradeoffs:

- `plex.lajas.tech` is normal HTTPS web access. LAN clients resolve it to the
  public Gateway VIP, and public clients reach the same Gateway through
  Cloudflare Tunnel.
- Direct Plex clients can still use Plex's native `:32400` access path, where
  preserving the original client IP is useful for Plex behavior and logging.

Those paths cannot safely share one Kubernetes `LoadBalancer` Service. When a
Cilium Gateway `HTTPRoute` points at a `LoadBalancer` Service that also uses
`externalTrafficPolicy: Local`, Cilium Gateway can return `no healthy upstream`.
Changing the Service to `externalTrafficPolicy: Cluster` makes the Gateway path
work, but it removes the direct Plex path's source-IP preservation. This matches
the behavior tracked in [cilium/cilium#41482](https://github.com/cilium/cilium/issues/41482).

**Decision**

Expose ClusterPlex with two Services:

- `clusterplex-pms-web`: a dedicated `ClusterIP` Service on port `32400`, used
  only as the Gateway API `HTTPRoute` backend for `plex.lajas.tech`.
- `clusterplex-pms`: a direct `LoadBalancer` Service for Plex client access on
  `10.138.0.228`, keeping `externalTrafficPolicy: Local` and publishing the
  optional direct name `pleks.lajas.tech`.

The `clusterplex-plex` `HTTPRoute` keeps the Cloudflare/ExternalDNS annotations
that publish `plex.lajas.tech` to `homelab-tunnel.lajas.tech`, but its backend
references `clusterplex-pms-web` instead of the direct LoadBalancer Service.
Cloudflared then forwards tunneled `*.lajas.tech` traffic to the public Gateway,
where Gateway API hostname routing selects the matching `HTTPRoute`.

Do not assign the Gateway VIP `10.138.0.226` to the direct Plex Service. That VIP
belongs to `kube-system/public-gateway` and should receive HTTPS traffic on
ports `80` and `443`; direct Plex `:32400` traffic stays on `10.138.0.228`.

**Consequences**

- Gateway-backed Plex access uses a normal ClusterIP backend and avoids the
  Cilium `no healthy upstream` failure mode.
- Direct Plex clients can still use `10.138.0.228:32400` or
  `pleks.lajas.tech:32400` while preserving client IPs with
  `externalTrafficPolicy: Local`.
- `plex.lajas.tech` must not be published by the direct LoadBalancer Service;
  it belongs to the Gateway/Cloudflare Tunnel path.
- Public DNS and Cloudflare Tunnel are separate layers: the HTTPRoute annotation
  points public DNS at `homelab-tunnel.lajas.tech`, while cloudflared's wildcard
  ingress rule forwards tunneled requests to the Gateway Service.
- Plex may see Gateway/Envoy as the peer on the HTTPS path unless it honors
  forwarded headers such as `X-Forwarded-For`. Real client IP preservation is
  guaranteed only on the separate direct Plex LoadBalancer path.

## Remove the Docker wrapper for Nix shell

**Context**

The Docker wrapper was originally added because not everyone has Nix installed.
However, it is not a good abstraction. Depending on how Docker (or Podman) was
installed, there may be permission issues, and it is slower than running Nix
directly on the host.

**Decision**

Remove the Docker wrapper and run the Nix development shell directly. While not
everyone has Nix installed, not everyone has the same Docker setup either.

**Consequences**

- Requires an additional step to install Nix, but this is a one-time setup.
- The `make tools` command has been removed, you now need to run `nix develop`
  directly. Although it can be added to the `Makefile`, this requires `make` to
  be installed, and not everyone has the same version of `make`.

## Remove HashiCorp Vault

**Context**

- HashiCorp changed their license, and it's no longer free/libre software.
  One of the highest priorities of this project is to minimize
  the usage of non-free software as much as possible, so I don't really
  want to keep Vault, especially considering the next point.
- Vault is fairly complex to maintain properly. This project only uses
  Vault for two things: basic key-value secret store and its API to
  create and manage secrets dynamically. With the new Kubernetes secret
  provider in External Secrets, both features can be replaced with
  Kubernetes's built-in secrets and API server.
- A related goal of using Vault as an identity provider for SSO will be
  discarded, and we'll use Authelia instead, which has a beta identity
  provider feature (or use another alternative).

**Decision**

Replace Vault with a simplier in-cluster global secret store.

**Consequences**

Unlike secret path in Vault, Kubernetes does not support `/` in object name.
We need to change secret convention from `path` to `name` and replace `/` with `.`.

Update secret generator config:

```diff
-- path: gitea/admin
+- name: gitea.admin
   data:
     - key: password
       length: 32
```

Update secret references in `kind: ExternalSecret`:

```diff
 remoteRef:
-  key: /gitea/admin
+  key: gitea.admin
```

## Manage package versions in tools container

**Context**

While Nix is reproducible, we need a way to control the versions of the tools and keep them up-to-date.
For example, if we update the nixpkgs hash (in `flake.nix`) from `abcd1234` to `defa5678`:

- `ansible`: 2.12.1 -> 2.12.6
- `terraform`: 1.2.0 -> 1.2.2
- `foobar`: 1.8.0 -> 1.9.0

That looks good. But when we update it from `defa5678` to `cdef9012`:

- `ansible`: 2.12.6 -> 2.13.0
- `terraform`: 1.2.2 -> 1.3.1
- `foobar`: 1.9.0 -> 2.0.0

This time it breaks `foobar` because the new major version contains a breaking change.

We can pin the specific version of each dependency in `flake.nix`,
however, the maintenance burden is too high (even with Renovate) because we need to update the version of each package regularly rather than just the nixpkgs hash.
Instead, we can just bump the nixpkgs hash and run some tests to ensure there is no breaking change.

**Decision**

Update the tests to ensure that the versions remain within the desired range (i.e. no breaking change).

**Consequences**

We have the rail guard from the tests to ensure that we don't upgrade to a new major version with breaking changes,
and we can make a conscious decision to take the necessary steps prior to upgrading to the new major version.

## Refactor the tools container from plain Dockerfile to [Nix](https://nixos.org)

**Context**

The previous implementation of the tools container is not reproducible, if someone builds it a few weeks after me, they will receive different versions of the tools.
Also, if you change something in the tool list, everything will be downloaded again, with no caching.

**Decision**

Move to Nix shell with a Docker wrapper, in case Nix is not available (see commit `adbaf32`).

**Consequences**

- All versions are pinned
- When you change the list of tools, rebuilding is much faster

## Combine dhcpd and tftpd to dnsmasq in PXE server

**Context**

[Original proposal from @Bourne-ID](https://github.com/khuedoan/homelab/issues/70):

> **Issue statement**
>
> The use of dhcpd is great for air-gap solutions where a new DHCP is required. However for some home networks which does not have the VLAN capability or for users who would like to use common router DHCP services, the use of DHCPD will cause duplicate DHCP servers and will result in potential network disruption, or will limit the ability to auto-provision the Metal stage of this project.
>
> **Proposed Solution: DHCP Proxy**
>
> Use DHCP Proxy services to add PXE features such as Next Server into this project. This allows for users to use the existing DHCP servers which may be locked down or incapable of using Next Server/PXE settings on their network to be able to auto-provision hardware through PXE (with certain common configurations, like static IP allocation or reduction in DHCP request ranges on the DHCP server)
>
> **Proposed Application: DNSMasq**
>
> DNSMasq in Proxy mode interoperates with existing DHCP servers over IPv4 to add features such as next-server, TFTP, etc. where such hardware is either locked or unconfigurable for such services. This would be an opt-in change, configurable through the pxe_server defaults file.
>
> **Proposed Target Audience**
>
> Users who either do not want to create their own VLAN or lack the hardware to configure such services. Users who want to use common router services for DHCP and have router access to configure static IP and/or DHCP allocation ranges.
>
> **Additional Risks with Proposed Change**
>
>   - Additional Surface Area for Break-Out Attacks: Originally this project is locked to its own DHCP/VLAN, so any break-outs should be contained accordingly. Using common home networks increases the surface area of break-out attacks if the deployment is compromised.
>   - Mitigation: Enrolment into this change is opt in only.
>
> **Proposed Next Steps**
>
> 1. Trial/Adopt/Halt - A discussion with all or a decision by the project maintainers to identify if this change should exist in this project or live on a fork.
> 2. Documentation (This is in flight in any situation).

**Decision**

Migrate to dnsmasq (see commit `f650c89`, thanks to [@Bourne-ID](https://github.com/Bourne-ID))

**Consequences**

- DHCP proxy is enabled by default because most people have a standard home network with existing DHCP server, but it can still be disabled to restore the previous behavior

## Migrate documentation from [mdBook](https://rust-lang.github.io/mdBook) to [MkDocs](https://squidfunk.github.io/mkdocs-material)

**Context**

mdBook is very minimal and light weight, which I personally prefer.
However, [Backstage TechDocs](https://backstage.io/docs/features/techdocs/techdocs-overview) which I plan to use currently only supports mkDocs.

**Decision**

Migrate documentation from mdBook to MkDocs (see commit `cd41343`).

**Consequences**

- We can no longer include only a portion of a file, see [facelessuser/pymdown-extensions#1462](https://github.com/facelessuser/pymdown-extensions/issues/1462).

## Choosing the base OS

**Context**

I've tried several distributions, and each has advantages and disadvantages.
Fedora has a good (enough) balance between stability and new features.

Alternatives considered:

- Fedora CoreOS (moved to Rocky in `7667254`):
    - Pros: automatic and atomic upgrade, immutable, quick installation
    - Cons: hard to run Ansible on (Python is not included)
- CentOS/Rocky Linux (moved to Fedora in `022b816`):
    - Pros: relatively stable (however we did encounter a breaking change [#63](https://github.com/khuedoan/homelab/issues/63), still not sure why)
    - Cons: kernel and packages are too old
- Debian: couldn't get it to work with PXE boot and Rocky Linux was sufficient so I didn't push any further
- Cluster API (previous attempt in ` a8e4a85`, I hope to get this to work someday):
    - Pros: control bare metal machines via Kubernetes API, open the possibility for autoscaling and autohealing
    - Cons: doesn't support simple WoL and shutdown via SSH (or similar)

**Decision**

Use Fedora as the base OS.

**Consequences**

`¯\_(ツ)_/¯`
