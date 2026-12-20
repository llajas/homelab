# Guacamole portal

Open https://guacamole.lajas.tech/ with Kanidm. The proxy allows only the configured subject and overwrites the identity header. Tomcat and guacd bind to loopback; never publish either directly. The portal and launcher have separate cookies and exact HTTPS callbacks. Both routes use the shared gateway and exclude Cloudflare DNS.

The KubeVirt section on Home shows opted-in guests from `apps/virtual-machines`. On each visit the portal checks Kubernetes DNS SRV records for their named Service ports. Open desktop launches a pinned RDP session in a new tab; use the displayed SSH command in your own terminal for key-only guests. Published Services may outlive stopped guests. This is not a power or health check. No VM or Secret API access, database writes or controller are needed for discovery. Settings → Connections and the existing KubeVirt folder remain manual. Manual connections still need explicit portal egress in network.yaml.

The VM chart owns `guest-catalog` and per-guest launcher egress in this namespace. Sync that chart first. Mount the entire ConfigMap directory so additions/removals propagate without a restart. Allow for kubelet refresh and DNS TTL, then reload Home. An absent inventory fails closed without preventing access to manual entries. The owner-only proxies must remain single-user until per-guest authorization exists. Removal is not session revocation; to revoke immediately also end existing tunnels and invalidate launcher sessions.

The database lives in system/cnpg-guacamole. Bootstrap only seeds an empty database from the matching web image, without guacadmin; subsequent starts preserve manual entries. Review SQL upgrades for image changes. Barman archives WAL continuously and takes a daily physical backup at 03:15 UTC to `s3://cnpg-guacamole/pg17-v1` on Garage (7-day recovery window). Restore into a separate cluster; this covers the portal database, not VM disks. Replace files/pg-guacamole-ca.crt from the public ca.crt on CA rotation. ESO can only read the application secret. Restart portal after DB credential rotation. Changing the owner requires a reviewed DB permission transfer and restarting both deployments.

Run `python3 test-discovery.py` to check the charts and `python3 check-portal.py` to verify the home extension, then confirm the owner sees Settings via SSO. To roll back the portal revert the app change only; keep the protected database and the original callback.

## Runtime updates

[ops/guacamole-runtime](https://git.lajas.tech/ops/guacamole-runtime) builds the web image (including the home extension) and the Node gateway (including session initialization) from one release. Update `webImage` and `gatewayImage` together using the same published version and each image’s own digest. Renovate groups these pins for review. Keep the site’s identity, database bootstrap, routes and network policy here; guest selection stays in `apps/virtual-machines`.

Merge when both browser services are idle: `Recreate` ends browser tunnels and resets sessions, not native SSH or RDP. Check the schema before upgrades. For this migration the bootstrap schema is unchanged; revert the entire GitOps change to restore both previous images and their code mounts together. Do not revert the database or guest data.

## Arch desktop via Guacamole

Use the shared `kube-system/public-gateway` HTTPS listener (10.138.0.226). `vm.lajas.tech` has its own HTTPRoute, not its own VIP. Both Pi-hole controllers can publish the gateway address: the route has no tunnel target and `external-dns.alpha.kubernetes.io/exclude: "true"` excludes it from Cloudflare DNS.

Cloudflared already forwards `*.lajas.tech` to the shared gateway. For normal tunnel publication, Cloudflare ExternalDNS selects gateways labeled `external-dns/public=true` and non-excluded routes; the `external-dns.alpha.kubernetes.io/target: homelab-tunnel.lajas.tech` annotation directs the CNAME to the tunnel. These are DNS filters, not checks made by cloudflared on requests. Keep the owner-only Kanidm check on every backend path. Check public DNS separately for stale or manual records (upsert-only).

Open https://vm.lajas.tech/ and enter the Arch `desktop` password after Kanidm. Credentials stay in memory for the connection; the RDP certificate is pinned in apps/virtual-machines/values.yaml. Verify a replacement fingerprint on the guest via trusted SSH before updating it. Native SSH and RDP are independent.

Start at the root again after 30 minutes, a rollout or lost reconnect. Active tunnels can outlast cookie expiry. Sign out of Guacamole and close the tab when finished. To revoke all sessions immediately, restart the login deployment; it generates fresh in-memory keys and reloads the identity binding. Restart it after identity rotation.

From this directory, run `helm lint . --set enabled=true` and `helm template guacamole . -n guacamole --set enabled=true`. Test the launcher inside the pod without logging into the guest: `kubectl -n guacamole exec -i deploy/login -c launch -- node --input-type=module < check.mjs`. This checks origin, input bounds, connection inventory and session revocation. Set `enabled: false` to withdraw the route and app without changing the shared gateway; check for stale DNS records.