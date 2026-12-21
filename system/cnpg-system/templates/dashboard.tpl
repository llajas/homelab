# The existing Grafana dashboard sidecar only watches monitoring-system.
apiVersion: v1
kind: ConfigMap
metadata:
  name: cnpg-overview
  namespace: monitoring-system
  labels:
    grafana_dashboard: "1"
data:
  cnpg-overview.json: |-
    {{- required "CNPG dashboard missing" (.Files.Get "files/cnpg-overview.json") | nindent 4 }}
