# Arch desktop via Guacamole

The private Cilium gateway advertises 10.138.0.236:443, separate from the public Cloudflare origin. Allow only authorized LAN clients to this VIP in UniFi. Do not publish a Cloudflare record.

After ops/homelab-identity PR 46 applies and publishes the guacamole owner subject and OIDC secret, set `enabled: true` here. This starts the login pod and attaches the internal-only HTTPRoute. Check both Pi-holes, public DNS absence, and an anonymous redirect to Kanidm. Confirm the owner (not another account) can launch and reconnect.

Open https://vm.lajas.tech/ and enter the Arch `desktop` password after Kanidm. Credentials stay in memory for the connection; the RDP certificate is pinned in files/launch.mjs. Verify a replacement fingerprint on the guest via trusted SSH before updating it. Native SSH and RDP are independent.

Start at the root again after 30 minutes, a rollout or lost reconnect. Active tunnels can outlast cookie expiry. Sign out of Guacamole and close the tab when finished. To revoke all sessions immediately, restart the login deployment; it generates fresh in-memory keys and reloads the identity binding. Restart it after identity rotation.

From this directory, run `helm lint . --set enabled=true` and `helm template guacamole . -n guacamole --set enabled=true`. Test the launcher inside the pod without logging into the guest: `kubectl -n guacamole exec -i deploy/login -c launch -- node --input-type=module < check.mjs`. This checks origin, input bounds, connection inventory and session revocation. Set `enabled: false` to withdraw the route and app while reserving the VIP; check for stale internal DNS before any VIP reuse.
