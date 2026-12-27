# Three-minute demo recording guide

Record the actual running app, not a slideshow. Use mock data only. Prepare a fresh demo
database and open `/docs`, the SQL query, MongoDB shell and two real LangSmith runs in tabs.

| Time | Show | Explain |
| --- | --- | --- |
| 0:00–0:20 | Overview: 10 visits, 3 technicians, 4 waiting | Text simulation is permitted; all data is mock |
| 0:20–0:45 | V001, Hindi confirmation | Structured extraction, typed JSON, three graph nodes |
| 0:45–1:05 | V010, full-slot scenario | No double booking; existing evening slot is held |
| 1:05–1:25 | V010, burning smell | Urgent human handoff; review queue and reason |
| 1:25–1:45 | V010, unknown repair price | Source-grounded FAQ abstains rather than inventing a quote |
| 1:45–2:00 | V010, changed-mind cancellation | Slot released and V011 promoted from waiting list |
| 2:00–2:15 | Select V002 manually, do-not-call reply | Suppression persisted; reservation not silently cancelled |
| 2:15–2:35 | SQL schedule + MongoDB handoff query | Relational constraints and flexible audit documents |
| 2:35–2:50 | Two actual LangSmith traces | Success, controlled provider failure and safe handoff |
| 2:50–3:00 | Integration page + eight-case results | Failure handling, tests and clear scope |

The eight-case report uses independent fresh databases. In the interactive app, earlier actions
change capacity, so run the sequence above or reseed into a new database before recording.

## Before submitting

- Run `pytest -q` and `python scripts/evaluate.py`.
- Run the PostgreSQL/MongoDB stack and show actual query output.
- Set LangSmith credentials and run `python scripts/trace_runs.py`; enable reviewer access.
- Record and attach a three-minute video. No video has been fabricated by the code generator.
- Add your actual video URL and shared trace URLs to the submission message.

The current shared traces and captured database evidence are linked in
[the submission index](submission.md). The video is the remaining external deliverable.
Set browser zoom to 100% before recording. The activity log shows real saved transcripts,
structured JSON, reasons and delivery state; expand a row rather than showing an empty panel.
Use the waiting-list section to show who is promoted after cancellation, and download the
schedule CSV if the reviewer wants to inspect the final plan.

## Be ready to explain in the 20-minute review

Why the model only extracts fields; why the reservation stays held on uncertainty; the
difference between cancellation and opt-out; how the unique constraint and transaction work;
why retries do not duplicate events; why two databases need an outbox; how lexical RAG abstains;
what demo mode does versus LLM mode; and what would change for real telephony and larger scale.
