# Arch desktop via Guacamole

Use the shared `kube-system/public-gateway` HTTPS listener (10.138.0.226). `vm.lajas.tech` has its own HTTPRoute, not its own VIP. Both Pi-hole controllers can publish the gateway address: the route has no tunnel target and `external-dns.alpha.kubernetes.io/exclude: "true"` excludes it from Cloudflare DNS.

Cloudflared already forwards `*.lajas.tech` to the shared gateway. For normal tunnel publication, Cloudflare ExternalDNS selects gateways labeled `external-dns/public=true` and non-excluded routes; the `external-dns.alpha.kubernetes.io/target: homelab-tunnel.lajas.tech` annotation directs the CNAME to the tunnel. These are DNS filters, not checks made by cloudflared on requests. Keep the owner-only Kanidm check on every backend path. Check public DNS separately for stale or manual records (upsert-only).

Open https://vm.lajas.tech/ and enter the Arch `desktop` password after Kanidm. Credentials stay in memory for the connection; the RDP certificate is pinned in files/launch.mjs. Verify a replacement fingerprint on the guest via trusted SSH before updating it. Native SSH and RDP are independent.

Start at the root again after 30 minutes, a rollout or lost reconnect. Active tunnels can outlast cookie expiry. Sign out of Guacamole and close the tab when finished. To revoke all sessions immediately, restart the login deployment; it generates fresh in-memory keys and reloads the identity binding. Restart it after identity rotation.

From this directory, run `helm lint . --set enabled=true` and `helm template guacamole . -n guacamole --set enabled=true`. Test the launcher inside the pod without logging into the guest: `kubectl -n guacamole exec -i deploy/login -c launch -- node --input-type=module < check.mjs`. This checks origin, input bounds, connection inventory and session revocation. Set `enabled: false` to withdraw the route and app without changing the shared gateway; check for stale DNS records.
