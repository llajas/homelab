{{/* Retain the original Sector Nu names and immutable selectors. */}}
{{- define "vibepollo.suffix" -}}
{{- if eq . "aku" -}}-aku
{{- else if ne . "sector-nu" -}}{{ fail "unknown Vibepollo host" }}
{{- end -}}
{{- end -}}
