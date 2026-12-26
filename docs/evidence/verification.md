# Verification record

Verified locally on Windows with Python 3.14:

- 19 automated tests passed; one real-database integration test skipped because PostgreSQL
  and MongoDB services are unavailable locally.
- All eight assignment scenarios passed the isolated evaluation runner.
- Ruff lint and format checks passed.
- JavaScript syntax check passed with `node --check src/vox/static/app.js`.
- Live HTTP smoke checks: `/health`, `/api/snapshot` and `/` returned 200.
- Seed state verified: 14 total visits, 10 scheduled, three technicians, four waiting-list entries.

Not locally verified: browser rendering (browser automation host unavailable), Docker build,
PostgreSQL/MongoDB runtime integration, paid model calls, or live LangSmith trace upload.
CI is configured to exercise real database services. Trace generation requires the user's key.
No demo video or shared trace URLs are represented as completed.
