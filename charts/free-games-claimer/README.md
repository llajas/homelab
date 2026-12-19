# Free Games Claimer

Add one entry under `elements` in `bootstrap/free-games-claimer-appset/applicationset.yaml`:

```yaml
- instance: fgc-pilot01
  schedule: '17 16 * * *'
  prime: 'true'
  gog: 'true'
  suspend: 'true'
```

Use a new, immutable fgc- DNS label (max 52 characters, not ending in -4k).
Check Application, namespace, PVC and item collisions first. Never reuse an ID.
Stagger daily schedules in UTC. Create a dedicated Login item `homelab-<instance>-vnc`
in the chart's Connect vault with a unique random VNC password in `password`.
No store credentials or cookies in Git. Run `python3 test/validate-free-games-claimer.py` from repo root.

## First login and renewal

Suspend in Git, wait for sync and drain **all** Jobs. Verify the network policy, Secret
projection and exclusive Longhorn claim before login. Only trusted operators may create
workloads or secret references. Restrict attach/port-forward to this namespace and the
owner's session. No Service or route. On a trusted workstation, from repo root:

```bash
set -o pipefail
n=fgc-pilot01
kubectl -n "$n" get cronjob "$n" -o json | python3 charts/free-games-claimer/login.py prime-gaming | kubectl -n "$n" create -f -
kubectl -n "$n" port-forward --address 127.0.0.1 job/"$n-login" 6080:6080
```

Open http://127.0.0.1:6080/?autoconnect=true with the private VNC password. The owner completes
login and MFA manually. In another terminal with the same `n`, use
`kubectl -n "$n" attach -it job/"$n-login"` for prompts (Esc when requested).
Stop the tunnel, remove the finished Job with `kubectl -n "$n" delete job "$n-login"`
and repeat for `gog` if enabled. Verify session reuse before changing suspend to 'false'.
Dry-run GOG can exit 1 on a giveaway. Monitor failed Jobs; treat logs, backups and
retained profiles as sensitive. Deleting a namespace can destroy even a retained PVC.
