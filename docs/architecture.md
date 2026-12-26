# Decisions and tradeoffs

1. **Deterministic policy around probabilistic extraction.** The LLM extracts a typed object.
   It never supplies SQL, makes bookings or grants itself permission to ignore consent.
   Recognized urgent/opt-out phrases are checked before a model call. This is a conservative
   baseline, not a guarantee of detecting every real-world safety phrase.
2. **One transaction for every booking event.** Idempotency lookup, slot allocation, response
   logging and outbox insertion commit together. PostgreSQL advisory locking coordinates
   workers, and a database uniqueness constraint remains the final double-booking guard.
   The global lock is deliberately simple for ten visits; partition by service-day/tenant
   and move extraction outside the lock with version checks when scaling.
3. **Preserve reservations under uncertainty.** No answer, invalid key, extraction failure,
   urgency and full requested slots never release the existing booking. Cancellation does.
   Do-not-call is a communication preference, not implicit visit cancellation.
4. **Waiting-list fairness.** Earliest eligible entry wins if its date, appliance skill,
   allowed slot and advance consent match. All four mock customers are pre-consented for
   any listed slot. No real customer should be booked from a waiting list without consent.
5. **Outbox instead of a distributed transaction.** PostgreSQL is authoritative and MongoDB
   is an audit projection. Retried `_id` upserts tolerate a crash between MongoDB success
   and marking the SQL row delivered. A real deployment uses a periodic worker; this demo
   flushes after events and exposes an explicit retry endpoint.
6. **Explainable small-corpus RAG.** Lexical retrieval and extractive answers avoid invented
   prices. Coverage is intentionally conservative. A larger corpus could add multilingual
   embeddings and evaluated similarity thresholds without weakening abstention.
7. **Text simulation first.** The assignment permits it. UI scenarios expose routing,
   decisions, structured JSON and queue changes clearly in a short review.
8. **SQL handoff queue.** Durable statuses and audited human endpoints replace a checkpointed
   suspended graph. There is no hidden in-memory approval state to lose on restart. Resuming
   an urgent case into a booking requires a fuller operator workflow in a future release.

## Known limits

- No live telephony, speech-to-text, booking-platform webhooks or outbound notifications.
- LLM and LangSmith require user-supplied credentials and separate live verification.
- Local SQLite is a one-worker demo. PostgreSQL is the concurrency-capable path.
- Initial schema creation uses SQLAlchemy `create_all`; existing schema changes need reviewed
  migrations before deploying upgrades. The generated SQL is the initial schema, not a migration system.
- A static four-slot local-time model omits travel, duration variation and technician breaks
  beyond the lunch gap. Real routing must include those constraints and explicit timezone storage.
- The dashboard shows the seeded service day; it does not silently roll persistent bookings to
  a new date. Start a fresh demo database for a newly seeded tomorrow.
- Shared bearer authentication is a demonstration gate; production needs operator identity and roles.
- PostgreSQL/MongoDB validation is automated in CI; it is skipped locally without services.
