# Demo recording and evidence capture runbook

## Status

Preparation only. The final video and screenshots have not yet been recorded.
Record only after restarting the latest production API and revalidating external HTTPS access.

## Recording objective

Create a 3–5 minute, authentic demonstration of the self-hosted multi-agent analyst.
Show the real production React application, real PostgreSQL execution, SQL provenance,
business findings, independent verification, and the full agent execution trace.

## Video sequence

1. Open the protected HTTPS application and authenticate. Do not record the email
   address, inbox, or one-time PIN.
2. Show the analyst workspace and API connection status.
3. Submit a benchmark-backed business question selected from the validated Text-to-SQL
   evaluation cases.
4. Show the actual returned findings and data.
5. Inspect submitted SQL and executed SQL separately.
6. Show verification approval, deterministic evidence checks, and limitations.
7. Show the complete agent trace through the Finalizer.
8. Briefly show benchmark evidence and automated test results.

## Screenshot checklist

- 01 — Main analyst workspace and connected API.
- 02 — Business summary and key findings.
- 03 — Returned data table and row count.
- 04 — Submitted and executed SQL.
- 05 — Verification status, notes, and limitations.
- 06 — Complete agent trace through Finalizer.
- 07 — Text-to-SQL benchmark report with measured results.
- 08 — Backend and frontend validation output.

## Capture and privacy requirements

- Use the production application served by FastAPI, not the Vite development server.
- Capture the real browser output. Do not fabricate, substitute, or alter result values.
- Hide personal email, one-time PINs, credentials, environment files, and unrelated
  desktop content.
- Keep browser zoom and window size consistent across screenshots.
- Save the original recording and unedited screenshots in artifacts/demo/.
- Do not publish a temporary tunnel URL as a permanent hosting address.

## Storage

- Video: artifacts/demo/video/
- Screenshots: artifacts/demo/screenshots/
- Benchmark evidence: artifacts/demo/benchmark-evidence/

## Remaining publication sequence

Complete recording and screenshots first, then publish the reviewed GitHub repository,
then LinkedIn, then portfolio integration, and finally resume integration.

## Release-candidate recording gate — 29 November 2026

### Local validation evidence

The latest local release candidate passed:

- Backend: 265 pytest tests.
- Frontend: 6 Vitest tests.
- Ruff, ESLint, and TypeScript compilation.
- Vite production build.
- Nine-case Qwen Text-to-SQL benchmark: 9/9 end-to-end.
- Live Qwen + LangGraph + MCP + PostgreSQL monthly trend validation.

The live monthly scenario returned 23 groups totaling 2,618 orders. June 2026 peaked at 220; March and April 2025 tied at 71. The deterministic evidence contract and Verification Agent both approved.

### Public release gate — still pending

The existing public deployment must first be updated to this source revision. Preserve the current LaunchAgent, private Unix socket, Tailscale Funnel, and mandatory authentication.

Before recording, verify public HTTPS health, confirm unauthenticated analysis returns HTTP 401, then complete an authenticated browser analysis against the updated backend. Re-run the monthly trend through the public frontend and verify the full result, SQL provenance, deterministic approval, limitations, and agent trace.

Do not record until all checks pass against the updated public version. The previous public deployment is not the release candidate.

### Recommended final demonstration

Show the authenticated React workspace, then demonstrate an all-status monthly trend request. Inspect all 23 monthly groups, the reconciled 2,618 total, peak and tied minimum, submitted and executed SQL, independent verification, and the complete multi-agent trace. Briefly show the nine-case benchmark and test evidence.

Capture unedited production-browser screenshots and the original recording in the existing `artifacts/demo/` directories. Hide credentials, authorization data, personal email, and unrelated desktop content.

After reviewing the media, publish the repository and integrate the project showcase into the existing portfolio. Resume integration remains subject to identifying and approving the correct current resume PDF.
