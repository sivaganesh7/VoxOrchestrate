"""Generate reproducible case results using fresh mock state for each scenario."""

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from vox.extraction import make_extractor
from vox.models import CallRequest
from vox.service import VisitService
from vox.storage import Database, metadata, outbox

complete = "Problem: refrigerator not cooling; landmark: City Library; morning"
cases = [
    ("Invalid key", "7", "", "", "invalid_key"),
    ("No answer", None, "", "", "no_answer"),
    ("Changed mind", "1", "Actually, I will not be home", "", "cancelled"),
    ("Vague time", "1", "Come sometime after lunch, maybe", "", "human_review"),
    ("Full slot", "3", complete, "", "human_review"),
    ("Safety concern", "1", "Burning smell from the appliance", "", "human_review"),
    ("Unknown price", "1", complete, "How much will the repair cost?", "human_review"),
    ("Opt out", "1", "Do not call me again", "", "opted_out"),
]
output = Path("docs/evidence")
output.mkdir(parents=True, exist_ok=True)
results = []
for number, (name, key, reply, question, expected) in enumerate(cases, 1):
    db = Database("sqlite:///:memory:")
    db.initialize()
    db.seed()
    result = VisitService(db, make_extractor()).process(
        CallRequest(
            visit_id="V010",
            event_id=f"evaluation-{number:02}",
            key=key,
            text=reply,
            question=question,
        )
    )
    results.append(
        {
            "case": number,
            "name": name,
            "expected": expected,
            "passed": result.status == expected,
            "actual": result.model_dump(mode="json"),
        }
    )
    if number == 6:
        with db.engine.connect() as conn:
            doc = conn.execute(select(outbox.c.document)).scalar_one()
            (output / "audit-document.json").write_text(
                json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8"
            )
    db.engine.dispose()
(output / "case-results.json").write_text(
    json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
)
Path("docs/schema.sql").write_text(
    "-- Generated from SQLAlchemy metadata. PostgreSQL dialect.\n"
    + "\n".join(
        str(CreateTable(t).compile(dialect=postgresql.dialect())) + ";"
        for t in metadata.sorted_tables
    ),
    encoding="utf-8",
)
print(f"{sum(r['passed'] for r in results)}/{len(results)} assignment cases passed")
if not all(r["passed"] for r in results):
    raise SystemExit(1)
