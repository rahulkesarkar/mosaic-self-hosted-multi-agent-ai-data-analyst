# Demo recording and evidence capture runbook

## Current status — 29 November 2026

The public production deployment passed the authenticated all-status monthly-trend workflow. Public HTTPS health, mandatory authentication, and the production browser analysis were verified after the deployment update.

**Still outstanding:** the final facecam recording, original screenshots, and portfolio integration. No media is claimed as captured or included until the actual files are reviewed.

## Recording objective

Record an authentic **8–10 minute** walkthrough of Mosaic. Explain the project motivation from Business Analyst experience, demonstrate the live application, and support engineering claims with actual execution output and saved benchmark evidence.

The dataset is synthetic. Do not imply the system was deployed at a former employer, generated measured enterprise savings, or achieved accuracy beyond the defined benchmark.

## Recording sequence

| Approx. time | Segment | What to show |
|---|---|---|
| 00:00–00:50 | Introduction and motivation | Facecam; project name; business-analysis workflow problem |
| 00:50–02:00 | Live application | Authenticated production React workspace; submit the validated all-status monthly order question |
| 02:00–03:15 | Analytical result | 23 monthly groups, 2,618 total, peak/minimum; show returned rows |
| 03:15–04:20 | Multi-agent execution | Expand the workflow trace and show the specialist-agent progression through Finalizer |
| 04:20–05:30 | SQL safety and provenance | Show submitted SQL and executed SQL separately; explain read-only validation and the automatic row limit |
| 05:30–06:50 | Product/stack context | Explain the local model, LangGraph orchestration, MCP tool boundary, PostgreSQL, and application architecture at a high level |
| 06:50–07:40 | Deterministic verification | Switch to Terminal and run the dedicated live monthly validation command below. Show its actual SQL, contract, result-reconciliation, and verifier output. |
| 07:40–08:30 | Agent architecture | Explain Supervisor, Planner, Schema Researcher, SQL Specialist, Business Analyst, Verification Agent, and deterministic Finalizer; distinguish LLM reasoning from deterministic controls |
| 08:30–09:15 | Evaluation | Show the nine-case benchmark JSON report and the test/lint/build evidence |
| 09:15–09:50 | Practical value | Relate the workflow to Business Analyst work; do not claim measured time savings or former-employer deployment |
| 09:50–10:00 | Close | Return to the app, state the project's limits, and show the project name/live URL |

The exact wording for each narration segment is in the recruiter walkthrough script already prepared in this conversation. The evidence commands below are aligned to this sequence.

## 06:50 deterministic-verification evidence

Run from the project root on the configured Mac:

\`\`\`bash
uv run python scripts/validate_monthly_trend_qwen.py
\`\`\`

This is a dedicated live acceptance script. It invokes the local Qwen model, LangGraph workflow, real stdio MCP server, and PostgreSQL. It is not an ordinary frontend question, a mock, or the nine-case benchmark. It executes the exact all-status monthly scenario described in the narration.

Show the actual output for:
- The submitted and canonical SQL scope.
- The 23 returned month groups and 2,618 total.
- Deterministic monthly contract and reconciliation checks.
- Peak and tied-minimum calculation.
- Verification Agent approval and SQL provenance.
- Final acceptance status and model/MCP call trace.

Only narrate checks that are actually present and passing in that run's output. Do not imply that the frontend has a dedicated page titled “Evidence Checks and Verification”; use the Terminal acceptance output for this segment.

## 08:30 benchmark and test evidence

Show the saved nine-case report without rerunning the benchmark:

\`\`\`bash
python3 -m json.tool artifacts/evaluation-reports/text-to-sql-qwen-final-completed-count-contract-20261129.json | less
\`\`\`

Press q to exit the report viewer.

For a fresh test result, run:

\`\`\`bash
uv run pytest -q
\`\`\`

Then run the frontend tests:

\`\`\`bash
cd frontend
npm test
\`\`\`

The previously recorded release validation was 265 backend tests and 6 frontend tests. Report the actual output of any rerun; do not edit or fabricate test output for the video.

## Screenshot checklist

Capture actual, unedited screenshots:

1. Authenticated production analyst workspace.
2. Monthly trend question in the application.
3. Final monthly result with all 23 groups and total.
4. Submitted SQL and executed SQL/provenance.
5. Workflow trace through Verification Agent and Finalizer.
6. Terminal monthly acceptance output.
7. Nine-case benchmark report showing summary metrics.
8. Backend and frontend test output.

The live frontend does not currently expose every deterministic contract assertion as a separate evidence panel. Use the dedicated Terminal run for those assertions.

## Capture and privacy requirements

- Use the authenticated production application, not a mock or fabricated screen.
- Do not record the password, browser password manager, authentication prompt contents, personal email, one-time PIN, API authorization header, or .env file.
- Do not expose unrelated desktop content.
- Keep browser zoom, terminal font size, and window layout consistent.
- Preserve the original recording and unedited screenshots; make edited copies separately.
- Do not publish local credentials or private runtime paths.
- The live demo is self-hosted and authentication-gated; never describe it as a guaranteed-uptime cloud service.

## Storage

- Video: artifacts/demo/video/
- Screenshots: artifacts/demo/screenshots/
- Benchmark evidence: artifacts/demo/benchmark-evidence/

These directories should only receive actual reviewed capture files. Do not create placeholder screenshots or empty video files.

## Publication and portfolio sequence

1. Complete and review the recording and screenshots.
2. Add only the reviewed media to the repository.
3. Integrate the project showcase into the existing portfolio website.
4. Resume integration remains subject to identifying and approving the correct current resume PDF.