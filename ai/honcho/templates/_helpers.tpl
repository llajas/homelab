{{/*
Env vars that redirect every Honcho LLM feature (chat + embeddings) to the
in-cluster Ollama OpenAI-compatible endpoint. Shared by the api and deriver
Deployments so the two containers can't drift out of sync.
*/}}
{{- define "honcho.llmEnv" -}}
{{- range .Values.llm.chatFeatures }}
- name: {{ . }}__MODEL
  value: {{ $.Values.llm.chatModel | quote }}
- name: {{ . }}__OVERRIDES__BASE_URL
  value: {{ $.Values.llm.baseUrl | quote }}
{{- end }}
- name: EMBEDDING_MODEL_CONFIG__MODEL
  value: {{ .Values.llm.embeddingModel | quote }}
- name: EMBEDDING_MODEL_CONFIG__OVERRIDES__BASE_URL
  value: {{ .Values.llm.baseUrl | quote }}
{{- end -}}
