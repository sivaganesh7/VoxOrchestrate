# Verification record

Verified locally on Windows with Python 3.14:

- 19 automated tests passed; one real-database integration test skipped because PostgreSQL
  and MongoDB services are unavailable locally.
- All eight assignment scenarios passed the isolated evaluation runner.
- Ruff lint and format checks passed.
- JavaScript syntax check passed with `node --check src/vox/static/app.js`.
- Live HTTP smoke checks: `/health`, `/api/snapshot` and `/` returned 200.
- Seed state verified: 14 total visits, 10 scheduled, three technicians, four waiting-list entries.

Subsequent verification:

- The desktop dashboard was visually inspected through Brave.
- GitHub Actions passed, including real PostgreSQL/MongoDB integration.
- LangSmith AWS US accepted both traces. Reading them back confirmed a successful booking
  and an intentional provider-error trace with a human-review outcome. Account-access links
  are saved in ignored `artifacts/trace-links.json`; reviewer sharing remains to be enabled.

Not verified: Docker image build or paid model calls. No demo video or publicly shared trace
URLs are represented as completed. API keys remain in the ignored local `.env` file.
