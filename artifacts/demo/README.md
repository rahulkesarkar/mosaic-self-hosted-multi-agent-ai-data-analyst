# Demo media and screenshot evidence

Mosaic's final recruiter-facing media is published.

- **Edited video:** [Mosaic 9:46 walkthrough MP4](https://github.com/rahulkesarkar/mosaic-self-hosted-multi-agent-ai-data-analyst/releases/download/mosaic-demo-2026-11-30/mosaic-final-demo.mp4)
- **Release page:** https://github.com/rahulkesarkar/mosaic-self-hosted-multi-agent-ai-data-analyst/releases/tag/mosaic-demo-2026-11-30
- **Portfolio page:** https://rahulkesarkar.github.io/projects/mosaic.html

The MP4 is a GitHub Release asset rather than a Git-tracked file because it is approximately 170 MB. The original local file and staged upload were checksum-verified as identical (SHA-256: `892737ce755843082a8c3c8340aba194d215e7f51bca680b49457cd76bf0669f`).

## Screenshot inventory

The following 11 full-resolution PNG captures are stored in `artifacts/demo/screenshots/` in this repository. The portfolio case-study page references these same files directly from this repository's `main` branch; the images are not duplicated in the portfolio repository.

| File | Evidence |
|---|---|
| [01-mosaic-workspace.png](screenshots/01-mosaic-workspace.png) | Authenticated Mosaic workspace |
| [02-completed-analysis.png](screenshots/02-completed-analysis.png) | Completed monthly analysis |
| [03-query-results.png](screenshots/03-query-results.png) | Query result output |
| [04-generated-sql.png](screenshots/04-generated-sql.png) | Generated SQL and provenance view |
| [05-agent-trace.png](screenshots/05-agent-trace.png) | Multi-agent workflow trace |
| [06-verification-evidence.png](screenshots/06-verification-evidence.png) | Verification evidence |
| [07-text-to-sql-01.png](screenshots/07-text-to-sql-01.png) | Text-to-SQL benchmark evidence — first view |
| [08-text-to-sql-02.png](screenshots/08-text-to-sql-02.png) | Text-to-SQL benchmark evidence — continuation |
| [09-backend-frontend-validation.png](screenshots/09-backend-frontend-validation.png) | Backend and frontend validation |
| [10-automated-test-results.png](screenshots/10-automated-test-results.png) | Automated test output |
| [11-authentication-security.png](screenshots/11-authentication-security.png) | HTTP 200 health and HTTP 401 unauthenticated-access checks |

## Evidence interpretation

Screenshots provide visual evidence of the application and captured validation output. The benchmark JSON, Python tests, frontend tests, source code and engineering notes remain the inspectable sources for implementation and measurement claims.

The live demo is self-hosted and authentication-gated. Credentials are not stored in the repository.
