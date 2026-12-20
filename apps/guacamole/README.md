# Guacamole portal

Open https://guacamole.lajas.tech/ with Kanidm. The proxy allows only the configured subject and overwrites the identity header. Tomcat and guacd bind to loopback; never publish either directly. The portal and launcher have separate cookies and exact HTTPS callbacks. Both routes use the shared gateway and exclude Cloudflare DNS.

The Arch desktop link opens the existing password prompt in a new tab. KRdp needs the password before connecting; do not save it in the database. For native entries use Settings → Connections. Only Arch RDP is allowed by guest egress today; add approved destinations to network.yaml alongside new entries. The KubeVirt folder is not automatic discovery.

The database lives in system/cnpg-guacamole. Bootstrap only seeds an empty database from the matching web image, without guacadmin; subsequent starts preserve manual entries. Review SQL upgrades for image changes. Barman archives WAL continuously and takes a daily physical backup at 03:15 UTC to `s3://cnpg-guacamole/pg17-v1` on Garage (7-day recovery window). Restore into a separate cluster; this covers the portal database, not VM disks. Replace files/pg-guacamole-ca.crt from the public ca.crt on CA rotation. ESO can only read the application secret. Restart portal after DB credential rotation. Changing the owner requires a reviewed DB permission transfer and restarting both deployments.

Run `python3 check-portal.py` to verify the home link, then confirm the owner sees Settings via SSO. To roll back the portal revert the app change only; keep the protected database and the original callback.

## Arch desktop via Guacamole

Use the shared `kube-system/public-gateway` HTTPS listener (10.138.0.226). `vm.lajas.tech` has its own HTTPRoute, not its own VIP. Both Pi-hole controllers can publish the gateway address: the route has no tunnel target and `external-dns.alpha.kubernetes.io/exclude: "true"` excludes it from Cloudflare DNS.

Cloudflared already forwards `*.lajas.tech` to the shared gateway. For normal tunnel publication, Cloudflare ExternalDNS selects gateways labeled `external-dns/public=true` and non-excluded routes; the `external-dns.alpha.kubernetes.io/target: homelab-tunnel.lajas.tech` annotation directs the CNAME to the tunnel. These are DNS filters, not checks made by cloudflared on requests. Keep the owner-only Kanidm check on every backend path. Check public DNS separately for stale or manual records (upsert-only).

Open https://vm.lajas.tech/ and enter the Arch `desktop` password after Kanidm. Credentials stay in memory for the connection; the RDP certificate is pinned in files/launch.mjs. Verify a replacement fingerprint on the guest via trusted SSH before updating it. Native SSH and RDP are independent.

Start at the root again after 30 minutes, a rollout or lost reconnect. Active tunnels can outlast cookie expiry. Sign out of Guacamole and close the tab when finished. To revoke all sessions immediately, restart the login deployment; it generates fresh in-memory keys and reloads the identity binding. Restart it after identity rotation.

From this directory, run `helm lint . --set enabled=true` and `helm template guacamole . -n guacamole --set enabled=true`. Test the launcher inside the pod without logging into the guest: `kubectl -n guacamole exec -i deploy/login -c launch -- node --input-type=module < check.mjs`. This checks origin, input bounds, connection inventory and session revocation. Set `enabled: false` to withdraw the route and app without changing the shared gateway; check for stale DNS records.
