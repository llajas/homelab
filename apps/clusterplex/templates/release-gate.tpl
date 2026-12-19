{{- if and (eq .Release.Name "clusterplex") (eq .Release.Namespace "clusterplex") }}
apiVersion: v1
kind: ServiceAccount
metadata:
  name: plex-release-gate
  annotations: {argocd.argoproj.io/sync-wave: "-2"}
automountServiceAccountToken: false
---
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata:
  name: plex-release-gate
  annotations: {argocd.argoproj.io/sync-wave: "-2"}
rules:
  - apiGroups: [apps]
    resources: [deployments]
    resourceNames: [clusterplex-pms, clusterplex-orchestrator]
    verbs: [get]
  - apiGroups: [apps]
    resources: [statefulsets]
    resourceNames: [clusterplex-worker]
    verbs: [get]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata:
  name: plex-release-gate
  annotations: {argocd.argoproj.io/sync-wave: "-2"}
subjects:
  - kind: ServiceAccount
    name: plex-release-gate
    namespace: clusterplex
roleRef:
  apiGroup: rbac.authorization.k8s.io
  kind: Role
  name: plex-release-gate
---
apiVersion: batch/v1
kind: Job
metadata:
  name: plex-release-gate
  annotations:
    argocd.argoproj.io/hook: Sync
    argocd.argoproj.io/sync-wave: "-1"
    argocd.argoproj.io/hook-delete-policy: BeforeHookCreation,HookSucceeded
spec:
  backoffLimit: 0
  activeDeadlineSeconds: 21600
  template:
    spec:
      restartPolicy: Never
      serviceAccountName: plex-release-gate
      automountServiceAccountToken: true
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
        fsGroup: 1000
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: gate
          image: python:3.13-alpine@sha256:2dafa4c95926379dcc636436837cce19e084c7c42cf65f141e011529febca06e
          command: [python, -I, -B, -c]
          args:
            - |
{{ .Files.Get "files/gate.py" | indent 14 }}
            - {{ printf "%s:%s" .Values.global.plexImage.repository .Values.global.plexImage.tag | quote }}
            - {{ printf "%s:%s" .Values.orchestrator.image.repository .Values.global.clusterplexVersion | quote }}
          env:
            - name: POD_UID
              valueFrom:
                fieldRef: {fieldPath: metadata.uid}
          resources:
            requests: {cpu: 5m, memory: 24Mi}
            limits: {cpu: 200m, memory: 64Mi}
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: [ALL]}
          volumeMounts:
            - {name: ticket, mountPath: /run/gate}
      volumes:
        - name: ticket
          emptyDir: {medium: Memory, sizeLimit: 1Mi}
{{- end }}
