# Temporary Radarr backfill (draft; not ready to enable)

This is an intentionally disabled, zero-replica candidate for a separate Radarr 7.0.3.10918 database. It must not control either existing movie library. The template adds no Service, route, indexer, downloader, scheduler, production credentials, or automatic search. Its separate Longhorn config PVC is retained by Argo on prune/deletion; retention is not a backup. The writable SMB mount is restricted to one subdirectory, not the legacy or 4K roots. The image tag matches the running legacy Radarr, not an immutable digest.

Do not merge or enable until the parent-chart render and runtime checks have been reviewed. `radarrBackfill.enabled` is absent/false by default; setting it true only creates a PVC and a Deployment held at zero replicas. Starting it requires a separately reviewed change to the replica count. No existing data, directory or download-client configuration is changed here.

## Proposed paths and categories: verify before creating anything

The shared SMB claim is mounted by legacy Radarr as `/plexmedia`, SABnzbd as `/downloads`, and RDTClient as `/data/downloads`. The proposed subdirectory `backfill/radarr-staging` is mounted as `/staging`. After validating share identity, no symlink escape, ownership and permissions, create only these empty directories as a separately reviewed operation:

| Purpose | Existing Radarr share view | Staging Radarr view | Client view |
| --- | --- | --- | --- |
| Isolated movie root | `/plexmedia/backfill/radarr-staging/movies` | `/staging/movies` | not needed |
| SAB completed downloads | `/plexmedia/backfill/radarr-staging/downloads/sab` | `/staging/downloads/sab` | `/downloads/backfill/radarr-staging/downloads/sab` |
| RDT completed downloads | `/plexmedia/backfill/radarr-staging/downloads/rdt` | `/staging/downloads/rdt` | `/data/downloads/backfill/radarr-staging/downloads/rdt` |

These are proposed paths, not verified directories. Confirm actual client reported paths, category semantics and remote-path mappings (including any subdirectories) before use. Use distinct, unused categories `radarr-backfill-sab` and `radarr-backfill-rdt`, never existing categories; configure only the selected client. Confirm those names do not already exist. Do not mount the share root or legacy libraries in the staging container. `subPath` requires the staging directory to exist before starting the pod.

## Review gates before a single manual acquisition

1. Render enabled and disabled parent charts; compare against the current production render and check no unrelated resources change. Verify SMB subPath containment and that both applications resolve each path to the same bytes, without writing outside the new staging subtree. Check available storage, restore/rollback plan and permissions before enabling.
2. Provision the isolated config and access securely; no public route. Do not copy the production database or API key. Configure authentication before access from other workloads. Create only the isolated movie root in this instance and verify its empty database and root. No Seerr, Recyclarr or Prowlarr integration until their behavior and ownership are reviewed.
3. Configure the selected client's separate category and tested path mapping; ensure legacy Radarr cannot manage staging-category queue items and staging Radarr cannot manage other categories. Do not guess or print credentials. Create a suitable 1080p quality profile without automatic upgrades, verify supported releases, and disable RSS/automatic searches and monitoring. Add only the chosen movie unmonitored, with search-on-add disabled. Validate effective settings and absence of queued downloads, not just UI labels.
4. After explicit go-ahead, run a single interactive search and select one 1080p release; verify download path, identity and resolution and import solely into `/staging/movies`. Confirm the 4K original and legacy library are unchanged. Validate duration, streams and playback before planning any independently reviewed copy/handoff. Never force an import into legacy Radarr: a downgrade can delete its original.

This draft has no configured profiles, client, indexers or search automation; a Helm render cannot prove runtime SMB isolation or acquisition behavior.
