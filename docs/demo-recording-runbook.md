# Demo recording and evidence capture runbook

## Current status — 30 November 2026

The edited project walkthrough and 11 final PNG screenshots have been published.

- Portfolio case study: https://rahulkesarkar.github.io/projects/mosaic.html
- GitHub Release: https://github.com/rahulkesarkar/mosaic-self-hosted-multi-agent-ai-data-analyst/releases/tag/mosaic-demo-2026-11-30
- Direct MP4: https://github.com/rahulkesarkar/mosaic-self-hosted-multi-agent-ai-data-analyst/releases/download/mosaic-demo-2026-11-30/mosaic-final-demo.mp4
- Project screenshots: `artifacts/demo/screenshots/`

The supplied MP4 is 9:46, 1920×1080, H.264 video with AAC audio. The SHA-256 of the original file and the staged release-upload copy matched:
`892737ce755843082a8c3c8340aba194d215e7f51bca680b49457cd76bf0669f`.

The video is a GitHub Release asset rather than a file committed into Git because it is approximately 170 MB and exceeds GitHub's normal 100 MiB per-file Git limit. The screenshots are committed to this repository.

## Recording objective and narrative

The completed walkthrough presents an authentic 8–10 minute walkthrough of Mosaic. It explains the motivation from Business Analyst experience, demonstrates the running application, and supports engineering claims with actual workflow output and saved benchmark evidence.

The dataset is synthetic. Do not imply the system was deployed at a former employer, generated measured enterprise savings, or achieved accuracy beyond the defined benchmark.

## Recorded sequence

| Approx. time | Segment | Evidence shown |
|---|---|---|
| 00:00–00:50 | Introduction and motivation | Project name and business-analysis workflow problem |
| 00:50–02:00 | Live application | Authenticated production React workspace |
| 02:00–03:15 | Analytical result | 23 monthly groups, 2,618 total, peak/minimum |
| 03:15–04:20 | Multi-agent execution | Specialist-agent progression through Finalizer |
| 04:20–05:30 | SQL safety and provenance | Submitted and executed SQL, read-only validation and automatic row limit |
| 05:30–06:50 | Product and stack context | Local model, LangGraph orchestration, MCP boundary, PostgreSQL and application architecture |
| 06:50–07:40 | Deterministic verification | Terminal monthly acceptance output |
| 07:40–08:30 | Agent architecture | Six LLM-driven roles and deterministic Finalizer |
| 08:30–09:15 | Evaluation | Nine-case benchmark and test/lint/build evidence |
| 09:15–09:50 | Practical value | Business Analyst motivation, limitations and project close |

The final supplied MP4 is 9:46. Timings above are approximate narrative segments, not frame-accurate chapter markers.

## Reproducing the monthly verification

Run from the configured Mac project root:

```bash
uv run python scripts/validate_monthly_trend_qwen.py
```

This is a dedicated live acceptance script. It invokes the local Qwen model, LangGraph workflow, real stdio MCP server, and PostgreSQL. It is not a mock-only test or the nine-case benchmark.

Review the actual output for:
- Submitted and canonical SQL scope.
- The 23 returned month groups and 2,618 total.
- Deterministic monthly contract and reconciliation checks.
- Peak and tied-minimum calculation.
- Verification Agent approval and SQL provenance.
- Final acceptance status and model/MCP call trace.

Only narrate checks that are actually present and passing in a given run. Do not imply that the frontend has a dedicated page titled “Evidence Checks and Verification”; use the Terminal acceptance output for those assertions.

## Reproducing benchmark and test evidence

Open the saved nine-case report without rerunning the model benchmark:

```bash
python3 -m json.tool artifacts/evaluation-reports/text-to-sql-qwen-final-completed-count-contract-20261129.json > /tmp/mosaic-benchmark-report-pretty.json
open -a TextEdit /tmp/mosaic-benchmark-report-pretty.json
```

For a fresh backend test result:

```bash
uv run ruff check src tests scripts
uv run pytest -q
```

For a fresh frontend validation:

```bash
cd frontend
npm run lint
npm test
npm run build
```

The recorded release validation was 265 backend tests and 6 frontend tests, with Ruff, ESLint, TypeScript compilation and the Vite production build passing. Report the actual output of any rerun; do not edit or fabricate test output.

## Published screenshot inventory

All 11 screenshots are committed under `artifacts/demo/screenshots/`:

1. `01-mosaic-workspace.png`
2. `02-completed-analysis.png`
3. `03-query-results.png`
4. `04-generated-sql.png`
5. `05-agent-trace.png`
6. `06-verification-evidence.png`
7. `07-text-to-sql-01.png`
8. `08-text-to-sql-02.png`
9. `09-backend-frontend-validation.png`
10. `10-automated-test-results.png`
11. `11-authentication-security.png`

The portfolio case-study page references the same image files directly from this repository's `main` branch; it does not keep a duplicate copy under `assets/images/mosaic/`. The case study presents the video first and the screenshot gallery below it.

## Capture and privacy requirements

- Use the authenticated production application, not a mock or fabricated screen.
- Do not record the password, browser password manager, authentication prompt contents, personal email, one-time PIN, API authorization header, or .env file.
- Do not expose unrelated desktop content.
- Keep browser zoom, terminal font size, and window layout consistent.
- Preserve original recording and screenshot files; make edited copies separately.
- Do not publish local credentials or private runtime paths.
- The live demo is self-hosted and authentication-gated; never describe it as a guaranteed-uptime cloud service.

## Publication layout

- **Video:** GitHub Release asset, linked above.
- **Mosaic screenshots:** `artifacts/demo/screenshots/`.
- **Benchmark report:** `artifacts/evaluation-reports/text-to-sql-qwen-final-completed-count-contract-20261129.json`.
- **Portfolio case study:** https://rahulkesarkar.github.io/projects/mosaic.html.

The portfolio page places the playable video immediately after the project title and before the technical case study and image gallery.
