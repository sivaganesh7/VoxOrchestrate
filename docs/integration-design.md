# Booking-platform integration · proposed design

**Boundary:** the existing platform owns customer consent and bookings. VoxOrchestrate owns
confirmation attempts and proposed schedule changes. This page is design-only; the shipped
application simulates calls and persists its own mock booking state.

```mermaid
flowchart LR
  B[Booking platform] -->|visit.created / visit.changed| I[Authenticated webhook inbox]
  I --> Q[Durable job queue]
  Q --> G[Calling → Detail → Decision]
  T[Telephony provider] -->|signed DTMF / transcript callback| I
  G --> F[FAQ + approved price list]
  G --> H[Human review console]
  G -->|conditional PATCH + booking version| B
  G --> P[(PostgreSQL: operational state + outbox)]
  P --> W[Outbox worker]
  W --> M[(MongoDB: transcripts + decisions)]
  W -->|confirmation.completed / handoff.created| B
```

| Contract | Purpose |
| --- | --- |
| `GET /v1/visits?date=YYYY-MM-DD` | Fetch visits, booking version and consent state |
| `GET /v1/technicians/availability?date=...` | Fetch authoritative skills and capacity |
| `POST /v1/confirmation-jobs` | Enqueue a batch with an idempotency key |
| `POST /webhooks/bookings` | Receive booking changes; deduplicate provider event IDs |
| `POST /webhooks/telephony` | Verify provider signature; normalize key/no-answer/transcript |
| `PATCH /v1/visits/{id}` + `If-Match` | Commit a decision only if the booking version still matches |
| `POST /v1/handoffs/{id}/resolution` | Record authenticated operator decision and audit note |

**Tables and documents.** PostgreSQL: `customers` (consent), `visits` (version/status),
`technicians`, `schedule` (unique technician/date/slot), `waiting_list`, `call_responses`,
`webhook_inbox`, `audit_outbox`. Inbox and version columns are proposed integration extensions.
MongoDB: `audit` documents keyed by event ID, containing transcript, extraction, decision,
source IDs and timestamps. Carry `visit_id`, `event_id` and `trace_id` end to end.

**Failure handling.** Acknowledge a webhook only after durable inbox storage; process
asynchronously. Retry transient provider failures with bounded exponential backoff and jitter;
dead-letter exhausted jobs for operators. Duplicate events return the saved result. A booking
version conflict triggers re-read/replan, never an overwrite. PostgreSQL failure means no
booking acknowledgement. MongoDB failure leaves the committed SQL outbox for retry. Unknown
FAQ, unsafe symptoms, ambiguous details or unavailable capacity become human work items.
Opt-out updates suppression immediately; no-answer retries must respect consent and contact hours.

**Deployment controls.** TLS, managed secrets, provider signature validation, tenant-scoped
authorization, limited transcript retention, encrypted storage, deletion workflows and audit
access controls. Monitor queue age, handoff backlog, provider failures, slot conflicts and
outbox lag. Begin with mock data; enable calls only to explicitly consented numbers.
