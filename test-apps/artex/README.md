# ARTEX static UI preview

Standalone preview chart, not the upstream backend chart. No API, runner, MCP, database or real assessments. The UI uses sample data. No objects render by default. This directory is outside the configured Argo CD stacks.

The static export is not bundled. The reference frontend is `web/` at the revision in Chart.yaml. In a clean copy of that frontend with its locked dependencies installed, `NEXT_PUBLIC_MOCK=1 npm run build:static` produces `web/out/`. Verify the export and place only its contents on a dedicated read-only preview claim with `index.html` at the root. Never use a data or credentials volume. Follow upstream licensing for distribution.

Render check: `helm template preview . --set previewClaim=demo`. An explicit claim renders an unprivileged static server and deny-all NetworkPolicy. No Service or Ingress. Preview via local port-forward only. Use an isolated namespace without additive allow policies. Pod network policies do not constrain browser-side JavaScript; use a separate browser profile and no real credentials.
