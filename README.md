# VoxOrchestrate

**A bilingual repair-visit confirmation workbench with an explainable agent flow.**

Ten visits. Three technicians. Four waiting-list customers. VoxOrchestrate confirms the plan,
extracts repair details, protects technician capacity and brings a human in when the answer
is unclear. All people, prices and phone identifiers are mock data. No telephone calls are made.

## Run in two minutes

Python 3.14 is the tested runtime. From the repository root:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock
.venv\Scripts\python -m pip install --no-deps -e .
Copy-Item .env.example .env
.venv\Scripts\python -m uvicorn vox.api:app --host 127.0.0.1 --port 8000
```

On Linux/macOS, use `.venv/bin/python` and `cp .env.example .env`.
Open **http://127.0.0.1:8000**. API documentation is at `/docs`.

The default is an honest, credential-free **demo mode**: a LangChain Runnable performs
deterministic bilingual extraction, a real LangGraph routes the workflow, and SQLite stores
local state. This mode does not make model calls. For the required two-database demonstration,
run the Docker stack below. Demo state persists across restarts and is seeded only once.
For a fresh demo, stop the server and set `DATABASE_URL=sqlite:///./fresh-demo.db` in `.env`.
The seed service date is tomorrow relative to the machine's date when first initialized.

## Submission and reviewer guide

Start with [the submission index](docs/submission.md) for the requirement-to-evidence mapping,
two shared LangSmith traces, live PostgreSQL/MongoDB evidence and the remaining video step.

The dashboard includes the calling prompt, Hindi/English scenarios, structured decision details,
technician schedule with CSV export, a human review dialog, waiting-list eligibility and a
searchable activity log. Transcripts, decisions and human notes survive reloads. The latest saved
agent decision is restored when the page opens. Audit delivery state is visible, with a retry
button when MongoDB is configured. Use browser zoom at 100% for the demo.

## PostgreSQL + MongoDB

```sh
docker compose up --build
```

This runs the same dashboard with PostgreSQL and MongoDB, persistent named volumes and
health checks. Only the web app is exposed, on loopback. The Compose database password is a
deliberate local-demo credential, not a deployment secret. Production needs managed credentials,
TLS, backups, migrations and authenticated operator identities.

```sh
docker compose exec postgres psql -U vox -d vox
docker compose exec mongo mongosh vox
```

Use [the SQL queries](docs/queries.sql), [MongoDB queries](docs/mongo-queries.js) and
[generated PostgreSQL schema](docs/schema.sql) in the demo.

**PostgreSQL is authoritative:** customers, visits, technicians, waiting-list eligibility,
call responses, final schedule and audit outbox. These need foreign keys, transactions and
uniqueness constraints. `UNIQUE(technician_id, service_date, slot)` prevents double booking.
A transaction-scoped PostgreSQL advisory lock serializes schedule mutations across API workers.
Event IDs are unique; replaying the same payload returns the original outcome. Reusing an ID
with different content returns HTTP 409.

**MongoDB stores flexible evidence:** transcripts, extracted JSON, decisions and human notes.
SQL commits the audit document in an outbox in the same transaction as the booking. MongoDB
delivery uses an idempotent `_id` upsert. If MongoDB is down, the booking succeeds and the
outbox stays pending. `POST /api/audit/retry` retries it. This is eventual consistency;
MongoDB is never the source of truth for capacity. A reference audit document generated from
an actual local SQL outbox is in [docs/evidence/audit-document.json](docs/evidence/audit-document.json).
It is **not** presented as proof of a live MongoDB write. Actual database evidence is captured
separately in [live-databases.json](docs/evidence/live-databases.json), including PostgreSQL
schema inspection, tomorrow's schedule query and a saved MongoDB Atlas human-handoff document.
To recapture it against your configured services after running a handoff scenario:

```sh
python scripts/capture_evidence.py
```

## Agent flow

```mermaid
flowchart LR
  E[Mock call event] --> C[Calling agent]
  C -->|confirm / reschedule| D[Detail agent]
  D -->|complete structured details| S[Decision agent]
  S -->|available| P[(Transactional schedule)]
  C -->|unclear / urgent / unknown FAQ| H[Human review queue]
  D -->|missing / ambiguous / provider error| H
  S -->|slot full| H
  C -->|cancel| W[Release slot and fill from waiting list]
  C -->|invalid key / no answer| K[Log and preserve reservation]
  C -->|do not call| O[Persist opt-out and hold booking]
```

The decision node invokes the transactional allocator, so the graph trace includes scheduling.
The model cannot write bookings. It returns validated `Details`; deterministic policy controls
consent, safety and capacity. Human handoff is a durable SQL queue with audited operator actions,
not a LangGraph checkpoint/interrupt. Human reviewers can add notes or cancel a visit; they
cannot silently override a safety hold into an automatic confirmation.

FAQ retrieval uses a small authored corpus of LangChain `Document` objects. A conservative
lexical retriever selects an unambiguous document, then an extractive generator returns its
answer with a source ID. Unknown or ambiguous queries abstain and hand off. This is a minimal
retrieval-augmented pipeline, not an embedding/vector-search demo. INR 299 is an inspection
fee, never an invented final repair quote. See [the FAQ corpus](src/vox/data/faq.json).

## Real model mode and tracing

Set these in your untracked `.env`:

```dotenv
EXTRACTOR_MODE=llm
OPENAI_API_KEY=your-key
OPENAI_MODEL=gpt-4.1-mini
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your-key
LANGSMITH_PROJECT=vox-orchestrate
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
```

Match the endpoint to the account's region. If you sign in at `aws.smith.langchain.com`,
use `LANGSMITH_ENDPOINT=https://aws.api.smith.langchain.com`; a mismatched region returns 403.

Restart the app. `ChatPromptTemplate` and `ChatOpenAI.with_structured_output(Details)` perform
real Hindi/English extraction. Provider requests have a timeout and one retry. Errors route to
a human. Demo mode accepts labeled fields and a small set of phrases; it is not a general NLU
model. The 10 [JSONL training examples](data/training.jsonl) illustrate the schema; no training is run.

Generate one successful and one deliberately failed trace:

```sh
python scripts/trace_runs.py
```

This requires a LangSmith key, but not an OpenAI key. It traces a deterministic successful graph
and a controlled provider timeout with a safe human handoff. Actual run links are written to
`artifacts/trace-links.json`. Open the runs and enable reviewer sharing in LangSmith.
No trace links are fabricated or pre-populated. Successful and controlled-failure trace uploads
have been verified against LangSmith AWS US. Real LLM outputs still need separate verification.

## Assignment cases

Each evaluation starts with fresh state so earlier cancellations cannot change later results.
The dashboard is a persistent workbench; changing a visit affects later scenarios.

| Case | Result | Booking policy |
| --- | --- | --- |
| Presses 7 | `invalid_key` | Log key, ask again, retain slot |
| Does not answer | `no_answer` | Log attempt, retain slot for follow-up |
| Confirms then will not be home | `cancelled` | Release slot; fill with eligible waiting-list customer |
| After lunch, maybe | `human_review` | Do not invent an exact time |
| Requested slot full | `human_review` | Keep original reservation |
| Burning smell | `human_review` | Urgent safety handoff; advise stopping use |
| Unknown repair cost | `human_review` | Abstain; never substitute inspection fee |
| Do not call again | `opted_out` | Suppress calls; keep booking for non-call review |

```sh
pytest -q
ruff check src tests scripts
ruff format --check src tests scripts
python scripts/evaluate.py
```

The [machine-readable results](docs/evidence/case-results.json) include reasons, routes and JSON.
Tests also cover Hindi, idempotency, concurrent duplicate events, unique-slot enforcement,
human cancellation, API authentication, invalid input, FAQ abstention and provider failure.
CI supplies disposable PostgreSQL and MongoDB for the real-database integration test. Locally
that test skips unless `TEST_POSTGRES_URL` and `TEST_MONGO_URL` are set. Use disposable databases:
the integration test recreates its relational tables.

## Structure

```text
src/vox/
  graph.py          # Conditional LangGraph orchestration
  extraction.py     # Demo and real LangChain extraction adapters
  rag.py            # Grounded FAQ retrieval and abstention
  service.py        # Booking policy, transactions and human review
  storage.py        # Relational schema, seed data and MongoDB outbox delivery
  models.py         # Input and structured-output contracts
  api.py            # FastAPI endpoints and optional bearer authentication
  static/           # Responsive operations dashboard, no frontend build required
tests/              # Behavioral, API and real-database integration tests
scripts/            # Reproducible evaluation and real trace generation
docs/               # Integration design, schema, queries and demo guide
data/               # Ten bilingual training examples
```

## Submission and operational boundaries

- [One-page integration design](docs/integration-design.md): proposed booking-platform APIs,
  webhooks, tables and failure handling. These external integrations are design-only.
- [Three-minute demo guide](docs/demo-guide.md): recording sequence and review talking points.
- [Architecture decisions](docs/architecture.md): tradeoffs and production follow-up.
- Two actual shared LangSmith traces are linked in [the submission index](docs/submission.md).
  The three-minute demo video still needs to be recorded and attached before submission.

This is a production-structured assignment implementation, not a deployed production service.
For the two-day scope, it deliberately avoids telephony, speech recognition, autonomous outbound
messages, custom model training and extra infrastructure. The app uses one global schedule lock
and may hold it during model extraction; this is correct for the small batch, but limits throughput.
SQLite is single-process demo mode only. Set `API_TOKEN` before exposing any operational endpoint;
the dashboard's sidebar can store that token for the browser session. Real deployment additionally
needs per-operator authorization, rate limits, background workers, migration management, retention
policies, observability alerts and tenancy isolation. Never use real customer data in this demo.

Implementation references: [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview),
[structured output](https://docs.langchain.com/oss/python/langchain/structured-output),
[LangSmith tracing](https://docs.langchain.com/oss/python/langchain/observability).
