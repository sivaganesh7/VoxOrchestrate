"""Small-corpus lexical retrieval with source-grounded, extractive generation."""

import json
from importlib.resources import files

from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda


class FAQ:
    def __init__(self):
        entries = json.loads(files("vox").joinpath("data/faq.json").read_text(encoding="utf-8"))
        self.documents = [Document(page_content=e["answer"], metadata=e) for e in entries]
        self.chain = RunnableLambda(self.retrieve) | RunnableLambda(self.generate)

    def retrieve(self, question: str) -> list[Document]:
        q = question.casefold()
        # No exact repair quotes in the source: never substitute the inspection fee.
        if any(x in q for x in ("repair cost", "repair price", "repair charge", "मरम्मत")):
            return []
        matches = [d for d in self.documents if any(k in q for k in d.metadata["keywords"])]
        return matches if len(matches) == 1 else []

    @staticmethod
    def generate(documents: list[Document]) -> dict:
        if not documents:
            return {
                "answer": "I don't have that answer in the FAQ. A human will follow up.",
                "source_id": None,
                "handoff": True,
            }
        d = documents[0]
        return {"answer": d.page_content, "source_id": d.metadata["id"], "handoff": False}

    def answer(self, question: str) -> dict:
        return self.chain.invoke(question)
