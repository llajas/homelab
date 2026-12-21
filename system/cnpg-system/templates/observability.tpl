apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: cnpg-observability
  namespace: {{ .Release.Namespace }}
  labels:
    release: monitoring-system
spec:
  groups:
    - name: cnpg.operator
      rules:
        - alert: CNPGOperatorUnavailable
          expr: |
            (sum(leader_election_master_status{job="{{ .Release.Namespace }}/cnpg-operator"}) or vector(0)) != 1
            or (max(kube_deployment_status_replicas_available{namespace="{{ .Release.Namespace }}",deployment="cnpg-operator"}) or vector(0)) < 1
          for: 2m
          labels: {severity: critical, service: cnpg, namespace: grafana, source_namespace: {{ .Release.Namespace | quote }}}
          annotations:
            summary: Cannot confirm a single active CloudNativePG operator leader
            description: Check operator pods, metrics targets, lease renewals and API latency. Automatic failover may be impaired.
        - alert: CNPGOperatorDegraded
          expr: |
            max(kube_deployment_status_replicas_available{namespace="{{ .Release.Namespace }}",deployment="cnpg-operator"})
              < {{ (index .Values "cloudnative-pg").replicaCount }}
          for: 10m
          labels: {severity: warning, service: cnpg, namespace: grafana, source_namespace: {{ .Release.Namespace | quote }}}
          annotations:
            summary: CloudNativePG operator is below the configured replica count
{{- range .Values.observability.clusters }}
{{- $job := printf "%s/%s" .namespace .name }}
{{- $match := printf `namespace="%s",job="%s"` .namespace $job }}
{{- $labels := printf `namespace: %q, cluster: %q` .namespace .name }}
{{- $alertLabels := printf `service: cnpg, namespace: grafana, source_namespace: %q, cluster: %q` .namespace .name }}
    - name: cnpg.{{ .namespace }}.{{ .name }}
      rules:
        - record: homelab_cnpg_expected_instances
          expr: vector({{ .instances }})
          labels: { {{ $labels }} }
        - record: homelab_cnpg_backups_enabled
          expr: vector({{ ternary 1 0 .backups }})
          labels: { {{ $labels }} }
        - alert: CNPGPrimaryUnavailable
          expr: |
            (count((cnpg_pg_replication_in_recovery{ {{ $match }} } == 0)
              and on(namespace,pod) (cnpg_collector_up{ {{ $match }} } == 1)) or vector(0)) != 1
            or (count(count by (ip) (kube_endpoint_address{namespace="{{ .namespace }}",endpoint="{{ .name }}-rw",ready="true"})) or vector(0)) != 1
          for: 2m
          labels: {severity: critical, {{ $alertLabels }} }
          annotations:
            summary: {{ $job }} lacks a verified single primary or ready RW endpoint
            description: Check the primary, endpoints, failover quorum and monitoring targets before intervening.
        - alert: CNPGRedundancyDegraded
          expr: |
            (sum(cnpg_collector_up{ {{ $match }} }) or vector(0)) < {{ .instances }}
            or (max(cnpg_pg_replication_streaming_replicas{ {{ $match }} }
              and on(namespace,pod) (cnpg_pg_replication_in_recovery{ {{ $match }} } == 0)) or vector(0)) < {{ sub .instances 1 }}
            or max(cnpg_collector_sync_replicas{ {{ $match }},value="expected"})
              > (max(cnpg_collector_sync_replicas{ {{ $match }},value="observed"}) or vector(0))
          for: 5m
          labels: {severity: warning, {{ $alertLabels }} }
          annotations:
            summary: {{ $job }} is below its instance, streaming or synchronous replica target
        - alert: CNPGReplicationLag
          expr: max by (pod) (cnpg_pg_replication_lag{ {{ $match }} }) > 30
          for: 5m
          labels: {severity: warning, {{ $alertLabels }} }
          annotations:
            summary: {{ $job }} replication lag exceeds 30 seconds
            description: Check the affected standby's WAL receiver, replay backlog and disk latency.
        - alert: CNPGStoragePressure
          expr: |
            min by (persistentvolumeclaim) (
              kubelet_volume_stats_available_bytes{namespace="{{ .namespace }}",persistentvolumeclaim=~"{{ .name }}-[0-9]+(-wal)?"}
              / kubelet_volume_stats_capacity_bytes{namespace="{{ .namespace }}",persistentvolumeclaim=~"{{ .name }}-[0-9]+(-wal)?"}
            ) < 0.15
          for: 10m
          labels: {severity: warning, {{ $alertLabels }} }
          annotations:
            summary: {{ $job }} has less than 15% free on a data or WAL volume
            description: Inspect retained WAL, replication slots and database growth. Do not delete WAL files manually.
{{- if .backups }}
        - alert: CNPGBackupStale
          expr: |
            time() - (max(barman_cloud_cloudnative_pg_io_last_available_backup_timestamp{ {{ $match }} }) or vector(0)) > 30 * 60 * 60
          for: 15m
          labels: {severity: critical, {{ $alertLabels }} }
          annotations:
            summary: {{ $job }} has no confirmed Barman backup within 30 hours
            description: Check ScheduledBackup, Backup, plugin metrics and object-store access.
        - alert: CNPGWALArchiveStalled
          expr: |
            (max(cnpg_collector_pg_wal_archive_status{ {{ $match }},value="ready"}
              and on(namespace,pod) (cnpg_pg_replication_in_recovery{ {{ $match }} } == 0)) or vector(-1)) != 0
            unless (max(cnpg_pg_stat_archiver_last_archived_time{ {{ $match }} }
              and on(namespace,pod) (cnpg_pg_replication_in_recovery{ {{ $match }} } == 0)) > time() - 600)
          for: 15m
          labels: {severity: critical, {{ $alertLabels }} }
          annotations:
            summary: {{ $job }} WAL archive queue stalled or unobservable
            description: Check the primary archiver, Barman logs, object-store access and free space.
{{- end }}
{{- end }}
