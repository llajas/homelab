{{/* Shared generation credentials for API and deriver only. */}}
{{- define "honcho.llmEnv" -}}
- name: HONCHO_TERRA_KEY
  valueFrom:
    secretKeyRef:
      name: honcho-openai
      key: apiKey
{{- range .Values.llm.chatFeatures }}
- name: {{ . }}__MODEL
  value: {{ $.Values.llm.chatModel | quote }}
- name: {{ . }}__OVERRIDES__BASE_URL
  value: "https://api.openai.com/v1"
- name: {{ . }}__OVERRIDES__API_KEY_ENV
  value: "HONCHO_TERRA_KEY"
- name: {{ . }}__OVERRIDES__PROVIDER_PARAMS__EXTRA_BODY__REASONING_EFFORT
  value: "none"
{{- end }}
- name: DERIVER_MAX_INPUT_TOKENS
  value: "4096"
- name: DERIVER_MAX_CUSTOM_INSTRUCTIONS_TOKENS
  value: "256"
- name: DIALECTIC_MAX_INPUT_TOKENS
  value: "4096"
- name: DIALECTIC_MAX_OUTPUT_TOKENS
  value: "1024"
- name: SUMMARY_MAX_INPUT_TOKENS
  value: "4096"
- name: SUMMARY_MAX_TOKENS_SHORT
  value: "1024"
- name: SUMMARY_MAX_TOKENS_LONG
  value: "1536"
- name: EMBEDDING_VECTOR_DIMENSIONS
  value: "1536"
- name: EMBEDDING_MODEL_CONFIG__DIMENSIONS_MODE
  value: "always"
- name: EMBEDDING_MODEL_CONFIG__ENCODING_FORMAT_MODE
  value: "float"
- name: EMBEDDING_MODEL_CONFIG__MAX_BATCH_SIZE
  value: "4"
- name: EMBEDDING_MAX_CONCURRENT_EMBEDDINGS
  value: "1"
- name: EMBEDDING_MODEL_CONFIG__OVERRIDES__API_KEY
  value: "ollama"
- name: EMBEDDING_MODEL_CONFIG__MODEL
  value: {{ .Values.llm.embeddingModel | quote }}
- name: EMBEDDING_MODEL_CONFIG__OVERRIDES__BASE_URL
  value: {{ .Values.llm.baseUrl | quote }}
{{- end -}}
