{{- $g := .Values.grafana }}
{{- if and (or $g.keepUnraid $g.keepKubernetes) (not $g.keepMirror) }}
{{- fail "provision the Keep pilot before enabling infrastructure mirrors" }}
{{- end }}
{{- if or (eq $g.keepMirror true) (eq $g.keepStage true) }}
apiVersion: onepassword.com/v1
kind: OnePasswordItem
metadata:
  name: keep-alert-ingest
  namespace: {{ .Release.Namespace }}
spec:
  itemPath: vaults/{{ .Values.onepassword.vault }}/items/keep-alert-ingest
---
# BasicAuth needs two Secret selectors. This is a fixed protocol literal, not a credential.
apiVersion: v1
kind: Secret
metadata:
  name: keep-protocol
  namespace: {{ .Release.Namespace }}
data:
  username: {{ "api_key" | b64enc | quote }}
{{- end }}
{{- if and $g.keepMirror $g.keepRemoveContact }}
{{- fail "remove contact only after disabling the mirror" }}
{{- end }}
{{- if or (eq $g.keepMirror true) (eq $g.keepRemoveContact true) }}
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: keep-contact
  namespace: {{ .Release.Namespace }}
  labels:
    grafana_alert: "1"
data:
  keep.yaml: |
    apiVersion: 1
    {{- if eq $g.keepRemoveContact true }}
    deleteContactPoints:
      - {orgId: 1, uid: keep-discord}
      - {orgId: 1, uid: keep-events}
    {{- else }}
    contactPoints:
      - orgId: 1
        name: Discord + Keep
        receivers:
          - uid: keep-discord
            type: discord
            disableResolveMessage: false
            settings:
              url: $__env{credential}
              use_discord_username: true
          - uid: keep-events
            type: webhook
            disableResolveMessage: false
            settings:
              httpMethod: POST
              url: http://127.0.0.1:19218/grafana
    {{- end }}
{{- if eq $g.keepKubernetes true }}
---
# Operator enforces namespace=grafana: only Grafana workload symptoms.
apiVersion: monitoring.coreos.com/v1alpha1
kind: AlertmanagerConfig
metadata:
  name: keep-kubernetes
  namespace: {{ .Release.Namespace }}
spec:
  route:
    receiver: keep
    groupBy: [namespace, alertname, deployment, pod]
    matchers:
      - {name: alertname, matchType: '=~', value: '^(KubePodCrashLooping|KubeDeploymentReplicasMismatch)$'}
      - {name: namespace, matchType: '=', value: grafana}
  receivers:
    - name: keep
      webhookConfigs:
        - url: https://keep.lajas.tech/backend/alerts/event/prometheus
          sendResolved: true
          httpConfig:
            followRedirects: false
            basicAuth:
              username: {name: keep-protocol, key: username}
              password: {name: keep-alert-ingest, key: password}
{{- end }}
{{- end }}
