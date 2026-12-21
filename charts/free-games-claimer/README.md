# Free Games Claimer — operator runbook

**Hold enrollment, including interactive login, until log privacy is fixed.** At the validated [upstream revision](https://github.com/vogler/free-games-claimer/tree/ecac99e583d3a100db8668953081c8af1df7356d), both stores print account names and `prime-gaming.js` lines 221, 231 and 423 can print redeemable codes. Suppress sensitive output before it reaches Pod stdout/stderr. Test both streams and collected logs with synthetic names and codes on success and error, including the login path. Filtering a dashboard is not enough. Keep debug and network recording off. Require owner permission for each store and separate authorization for real claims.

At Git revision `06916201722c993488c61a24071bee352336e799`, Argo reconciled an **empty** list. Three synthetic family configurations passed render and login-helper checks. A synthetic cookie survived a Chromium restart on `emptyDir` with the entrypoint overridden. That did **not** test Pod replacement, Longhorn exclusivity, Secret delivery, network enforcement, VNC startup, authentication, scheduled execution, log privacy, eligibility or claims. Qualify one authorized pilot before adding more. Epic is excluded because its interactive challenges are unreliable in containers.

## What runs

Argo's `free-games-claimer-appset` deploys [the list generator](../../bootstrap/free-games-claimer-appset/applicationset.yaml) (`argocd/free-games-claimer-instances`). Each `instance` names one Application, Helm release, dedicated namespace and CronJob. All track `ops/homelab` master and use this chart. Argo auto-prunes and self-heals: change Git, not the live CronJob. Never copy templates or share an instance between people.

The scheduled Job runs Prime Gaming (Luna) then GOG, skipping disabled stores. It attempts the second even if the first fails; either failure makes the Job fail. It uses `SHOW=1`, `NOWAIT=1` and **makes real claims**. The 2 GiB Longhorn `ReadWriteOncePod` (RWOP) claim `<instance>-data` mounts at `/fgc/data`, including Chromium's `browser` profile. Treat that volume and its backups as active credentials. No Service or route is needed. The namespace policy denies ingress and permits cluster DNS and external IPv4 HTTPS, not just store domains.

## Add a user, initially suspended

1. From the repository root use Bash, Python 3 with PyYAML, Helm 3 and kubectl on a trusted workstation. Check `kubectl config current-context`. Restrict workload creation, Secret access, logs, exec, attach and port-forward to trusted operators for this namespace. Never grant broad cluster access for login.
2. Choose a fresh opaque `fgc-` DNS label (lowercase letters, digits and internal hyphens, alphanumeric after the prefix and at the end, at most 52 characters, no `-4k` suffix). Check Git history, Argo Applications, namespaces, retained volumes and vault titles for collisions. Never rename or recycle an ID.
3. In the Connect vault selected by `onePasswordVault` in [values.yaml](values.yaml), create one dedicated **Login** item named `homelab-fgc-pilot01-vnc` for the example below. Substitute the actual ID. Set `password` to a unique random VNC password. Do not add store credentials, cookies, MFA seeds or other secrets. Connect projects `homelab-<instance>-vnc` through OnePasswordItem `<instance>-vnc` into the same-named Secret; only `password` supplies `VNC_PASSWORD`.
4. In `spec.generators[0].list`, replace `elements: []` with `elements:` and indent this list beneath it, or append just one item to the existing list. Keep flags quoted and enable at least one store.

```yaml
- instance: fgc-pilot01
  schedule: '17 16 * * *'
  prime: 'true'
  gog: 'true'
  suspend: 'true'
```

5. Run `python3 test/validate-free-games-claimer.py` and `git diff --check`. Review the list diff and publish only the intended edit to master. Repeat these checks for updates. Wait for bootstrap and child to show Synced/Healthy at the intended revision; check the actual generated parameters and live suspension too.

```bash
n=fgc-pilot01  # set in each terminal; replace for the actual owner
kubectl -n argocd get applications free-games-claimer-appset "$n"
kubectl -n argocd get applicationset free-games-claimer-instances -o jsonpath='{.status.conditions}'
kubectl -n "$n" get cronjob "$n" -o custom-columns='NAME:.metadata.name,SUSPENDED:.spec.suspend,UTC:.spec.schedule,ACTIVE:.status.active,LAST:.status.lastScheduleTime'
kubectl -n "$n" get jobs,pods,pvc,networkpolicy,onepassworditems.onepassword.com
kubectl -n "$n" get secret "$n-vnc" -o go-template='{{if index .data "password"}}password present{{else}}STOP: missing password{{end}}{{"\n"}}'
```

Expect a bound RWOP claim, the correct item path and Secret owner UID matching the item, and `<instance>-private` covering all Pods. Never dump Secret YAML. Before real login, test with disposable state: verify a second benign mount cannot run while the first holds the claim, then remove both probes. Verify a working local VNC password prompt via loopback, rejection of an incorrect password and denial of direct Pod ports 5900/6080 from an unrelated Pod with known working connectivity. Check DNS and store HTTPS from the workload. Stop if any check fails; do not weaken storage or expose VNC.

## Pause, update or disable

Set only that entry's `suspend: 'true'` in Git. Repeat the checks above until live suspension is true, no Job is active or queued and no Pod is running, pending or terminating. Close tunnels. Suspension does not cancel existing Jobs. Let them finish or, if cancellation is authorized, delete the specific Job and confirm its Pods are gone. Check store history for partial claims. `Forbid` covers only the same CronJob; the entrypoint removes Chromium's lock. **Never overlap manual, login or scheduled runs.** Coordinate one operator at a time.

Leave suspended for a reversible disable. This retains sessions; revoke them at the stores if access must stop. To update, edit the same entry while paused. `schedule` accepts only daily `minute hour * * *` in UTC, single spaces, no leading zeroes (e.g. `7 9 * * *` for 09:07 UTC). Stagger users. Authenticate newly enabled stores; disabling one does not erase its cookies. To rotate VNC, change the dedicated item's password, confirm Secret resourceVersion changes and verify the new password in a fresh Job. Never switch owners on an existing profile.

## First login, renewal and dry-run check

After the privacy and isolation checks, suspend and drain as above. Use one enabled store at a time. [login.py](login.py) derives a temporary Job from the live template with `DRYRUN=1`, `NOWAIT=0`, a 600-second login timeout and interactive input. It checks scheduled activity, not independent Jobs. A dry run still contacts the store and writes session state.

```bash
set -o pipefail
store=prime-gaming  # or gog
kubectl -n "$n" get cronjob "$n" -o json | python3 charts/free-games-claimer/login.py "$store" | kubectl -n "$n" create -f -
```

Only on successful creation, wait for the Pod to run, then:

```bash
kubectl -n "$n" port-forward --address 127.0.0.1 job/"$n-login" 6080:6080
```

Open `http://127.0.0.1:6080/?autoconnect=true` locally and enter the private VNC password. In a second terminal with the same `n`, run `kubectl -n "$n" attach -it job/"$n-login"` for prompts; press Esc when requested. The owner enters credentials and completes MFA in the store browser only. Check the intended account. For CAPTCHA, device approval or consent, let the owner resolve it normally. If blocked, stop, leave suspended and use the official store manually. Never automate a bypass or repeatedly retry a lockout.

Wait for browser exit, inspect the outcome below, close the tab and stop the forward with Ctrl-C. Remove the finished Job with `kubectl -n "$n" delete job "$n-login" --ignore-not-found --wait=true` (automatic TTL 900 seconds after finish). Confirm the Pod is gone. Repeat the dry run in a **fresh Pod** on the same claim: require the correct signed-in account and offer check without another login. Repeat separately for the other enabled store. On expiry, unexpected sign-in or MFA timeout, pause and repeat this section before resuming.

## Execute and verify

**Manual real run:** only with claim permission, suspended and drained, after successful session reuse. This clones all enabled stores, not the dry-run helper. Run once; do not retry an ambiguous result.

```bash
j="${n}-manual"
kubectl -n "$n" create job "$j" --from="cronjob/$n"
```

**Scheduled real runs:** after any manual Job finishes, clean it up with `kubectl -n "$n" delete job "$n-manual" --wait=true` and confirm no active Pods. Set `suspend: 'false'` in Git only when ready for an immediate run: the controller can catch up a missed start within 900 seconds. Verify the live flag, `lastScheduleTime` and a new Job owned by the CronJob. A manual Job does not prove scheduling.

```bash
kubectl -n "$n" get jobs --sort-by=.metadata.creationTimestamp
# Set j to the exact Job name from the list (login, manual or scheduled).
kubectl -n "$n" describe job "$j"
kubectl -n "$n" get pods -l "job-name=$j"
# Only after log remediation, in a private, unrecorded terminal:
kubectl -n "$n" logs "job/$j" -c claimer --timestamps --tail=100
```

Check each store independently. `Complete` only means the process succeeded. Compare the offer, account and time with the owner's store records: GOG library/order history or Prime/Luna claimed offers. A code issued by Prime is not a redeemed game: the owner must redeem privately at the indicated provider and check the destination library. Never put codes or raw logs in tickets. Record only sanitized outcomes: newly owned, code pending redemption, already owned, no eligible offer, or failed/unknown. A dry run cannot prove a claim. If sensitive output appears, suspend, restrict access to affected logs and copies, notify the owner and revoke exposed credentials/sessions as appropriate.

## Troubleshooting

| Symptom | Action |
|---|---|
| Missing child or stale schedule | Check generator conditions, duplicate IDs, required string fields, Helm validation, Argo revision and default project sync windows. Check UTC, suspension, prior active Job and missed-start deadline. |
| Pending or configuration error | Run `kubectl -n "$n" get events --sort-by=.metadata.creationTimestamp`. Check Longhorn health, RWOP contention, item title/vault, operator reconciliation and nonempty password key. Do not force detach a live profile. |
| VNC unavailable | Check Job lifetime, Pod state, attach/port-forward RBAC and local port conflicts. Retry the tunnel only against the intended running Job. Keep the image entrypoint and `SHOW=1`; the default headless shell was absent in testing. |
| Failed Job or no offers | Check both stores, sign-in, subscription, region, linked accounts, offer dates, DNS/TLS, store UI changes and Pod termination reason. GOG dry run can exit 1 on a giveaway; verify in the browser rather than ignoring all failures. No automatic retry; Job deadline is 1800 seconds. Monitor failed Jobs and missing daily starts directly: history keeps only one success and two failures. |

## Upgrade and rollback

The digest in `values.yaml` affects **every** instance. Suspend and drain all first. Record the working Git revision and pullable image digest, back up each idle profile securely and verify restore separately. Check upstream changes to store URLs, login flags, log output, entrypoint and Chromium profile compatibility. Update the pinned digest and source comment together, not a floating tag. Run the validator, inspect the rendered diff and test disposable data before publishing. Verify every child template and pilot Pod image ID, repeat privacy, isolation and fresh-Pod dry runs, then resume one authorized pilot before others.

On regression, suspend and drain again. Revert only the faulty Git change, preserving suspension and all user entries. Confirm Argo and the live template return to the known-good digest. If the new browser migrated state incompatibly, restore the matching protected backup while idle with owner approval, or reauthenticate with clean state. Recheck session reuse before resuming. Git rollback cannot undo claims or restore deleted data.

## Remove one user and dispose of data separately

1. Suspend, drain and revoke the owner's store sessions. Record the exact PVC UID, PV, reclaim policy and CSI volume handle. Confirm retention instructions and any required protected backup **before** deletion.
2. Remove only that list item in Git (`elements: []` if last). Validate and publish. Verify the generated Application disappears, CronJob, Jobs, Pods, policy, OnePasswordItem and projected Secret are gone, and other users are unchanged. Investigate orphaned resources before deleting anything manually. Retire the dedicated vault item only when authorized and no longer referenced.
3. Expect `<instance>-data` to remain (`Prune=false,Delete=false`). Keep its namespace restricted. These annotations do not protect against direct PVC or namespace deletion. Do not remove either as routine rollback.
4. **Only with explicit disposal approval**, recheck context, owner, recorded IDs and absence of mounts. `kubectl -n "$n" delete pvc "$n-data"` can destroy the backing disk under Longhorn's Delete policy. Verify PVC, PV and Longhorn volume by recorded handle; for Retain, arrange separate authorized storage cleanup. Inventory all remaining namespaced resources before separately removing an empty dedicated namespace. Handle snapshots, external backups and logs under their own retention policies. Never reuse the ID.
