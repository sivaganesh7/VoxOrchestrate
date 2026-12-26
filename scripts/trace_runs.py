"""Produce two real LangSmith runs. Never fabricate trace IDs or links."""

import json
import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from langchain_core.runnables import RunnableLambda
from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith import Client, trace

from vox.extraction import make_extractor
from vox.models import CallRequest
from vox.service import VisitService
from vox.storage import Database

load_dotenv()
if not os.getenv("LANGSMITH_API_KEY"):
    raise SystemExit("Set LANGSMITH_API_KEY in .env before generating traces.")
os.environ["LANGSMITH_TRACING"] = "true"
client = Client()
links = {}


def fail(_):
    raise TimeoutError("Intentional provider timeout for assignment failure evidence")


for name, extractor in (
    ("successful-confirmation", make_extractor()),
    ("failed-provider-with-handoff", RunnableLambda(fail)),
):
    run_id = uuid4()
    db = Database("sqlite:///:memory:")
    db.initialize()
    db.seed()
    service = VisitService(db, extractor)
    try:
        with trace(
            name,
            run_type="chain",
            id=run_id,
            client=client,
            project_name=os.getenv("LANGSMITH_PROJECT", "vox-orchestrate"),
            inputs={"scenario": name},
        ) as run:
            result = service.process(
                CallRequest(
                    visit_id="V001",
                    event_id=str(run_id),
                    key="1",
                    text="Problem: leaking; landmark: Library; morning",
                )
            )
            run.end(outputs=result.model_dump(mode="json"))
            if name.startswith("failed"):
                raise RuntimeError(
                    "Controlled failure: provider timed out; graph handed off safely."
                )
    except RuntimeError:
        pass
    finally:
        db.engine.dispose()
    wait_for_all_tracers()
    client.flush()
    links[name] = client.get_run_url(
        run=client.read_run(run_id),
        project_name=os.getenv("LANGSMITH_PROJECT", "vox-orchestrate"),
    )
Path("artifacts").mkdir(exist_ok=True)
Path("artifacts/trace-links.json").write_text(json.dumps(links, indent=2), encoding="utf-8")
print(json.dumps(links, indent=2))
print("Open each run in LangSmith and enable sharing if your reviewer needs public access.")
