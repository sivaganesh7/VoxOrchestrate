# Voice AI agent assignment — submission index

VoxOrchestrate is a mock repair-visit confirmation workbench. Text simulation is the
assignment's permitted interaction mode. All customer names and identifiers are synthetic.

## Deliverables

| Requirement | Implementation / evidence |
| --- | --- |
| Setup instructions and runnable code | [README](../README.md), [Docker Compose](../compose.yaml) |
| Calling agent: confirm, cancel, reschedule, invalid key, no answer | [Graph](../src/vox/graph.py), persisted `call_responses`, dashboard scenarios |
| Hindi/English structured details | [Extraction adapters](../src/vox/extraction.py), [typed schema](../src/vox/models.py) |
| Technician allocation, waiting list, human handoff and reasons | [Transactional service](../src/vox/service.py), dashboard schedule/review/activity views |
| LangGraph state and conditional routing | [Flow diagram in README](../README.md#agent-flow) |
| LangChain prompts and model adapter | `ChatPromptTemplate` and `ChatOpenAI.with_structured_output(Details)` in the extraction module |
| Authored RAG FAQ and prices | [FAQ corpus](../src/vox/data/faq.json), [retriever](../src/vox/rag.py); inspection INR 299, cancellation INR 0, repair quote unknown |
| PostgreSQL schema and schedule query | [Schema](schema.sql), [SQL queries](queries.sql), [actual database capture](evidence/live-databases.json) |
| MongoDB transcript, JSON and decision; handoff query | [MongoDB queries](mongo-queries.js), `saved_document` and `mongo_results` in the actual database capture |
| No double booking | Unique technician/date/slot constraint, transactional allocation, concurrency tests |
| One-page integration design | [Diagram, APIs, webhooks, tables and failure handling](integration-design.md) |
| Eight required test cases | [Reproducible results](evidence/case-results.json), `python scripts/evaluate.py` |
| Ten Hindi/English JSONL examples; no training | [Training examples](../data/training.jsonl) |
| Successful and failed LangSmith runs | Shared links below |
| Three-minute demo video | **Still to record and attach.** Follow the [timed demo guide](demo-guide.md). |

## Shared LangSmith traces

- [Successful confirmation](https://aws.smith.langchain.com/public/119eeab2-fef6-49c5-b043-3d320bf4b394/r)
- [Controlled provider failure with safe human handoff](https://aws.smith.langchain.com/public/6fbcdbbf-bfe4-4f93-a436-7c229e085ba4/r)

Both traces were uploaded and read back to verify their outcome and error status. The failure
is deliberately injected to demonstrate handling; it is not represented as an actual provider
outage. These traces use deterministic extraction and do not prove a live LLM call.

## Verification

The local verification run passed **21 tests with no skips**, including real PostgreSQL and
MongoDB integration. The eight assignment cases passed independently with fresh state.
Python lint/format checks and JavaScript syntax checks passed. A DOM smoke check exercised
dashboard rendering, activity filtering, result details and review validation/submission.

`live-databases.json` is a read-only capture from running PostgreSQL and MongoDB Atlas:
server versions, actual schema inspection, ten tomorrow-schedule rows, the handoff query and
a saved transcript document. Reproduce it with `python scripts/capture_evidence.py` after
configuring both databases and running a human-handoff conversation.

## Honest scope for the review

Default extraction is deterministic, supports authored Hindi/English phrases and labeled fields,
and runs without a model key. LLM mode is implemented but requires `OPENAI_API_KEY` and
`EXTRACTOR_MODE=llm`; do not describe the deterministic demonstration as a live model call.
The RAG corpus uses lexical retrieval and source-grounded extractive answers. Human handoff
is a durable SQL queue with audited notes/cancellation, not a suspended LangGraph checkpoint.
Live phone calls and booking-platform integration are outside this assignment implementation.

Record the video against a fresh service date. Demo actions persist: a cancellation or opt-out
changes later scenarios. Use a separate database for repeated recordings instead of deleting
the current workbench state.
