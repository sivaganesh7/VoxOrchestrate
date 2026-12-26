from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from vox.extraction import safety_flags
from vox.models import Details
from vox.rag import FAQ

PROMPT = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."


class AgentState(TypedDict, total=False):
    key: str | None
    text: str
    question: str
    status: str
    reason: str
    message: str
    details: dict | None
    faq: dict | None
    route: list[str]


def build_graph(extractor, allocate=None):
    faq = FAQ()

    def calling(s):
        flags = safety_flags(s["text"])
        status, reason, message = "collecting", "Customer selected a follow-up.", ""
        if flags["opt_out"]:
            status, reason, message = (
                "opted_out",
                "Customer withdrew call consent.",
                "We will not call you again.",
            )
        elif flags["urgent"]:
            status, reason, message = (
                "human_review",
                "Urgent appliance safety concern.",
                "Stop using the appliance. A human must review this urgently.",
            )
        elif flags["cancel"] or s["key"] == "2":
            status, reason, message = (
                "cancelled",
                "Customer cancelled the visit.",
                "Your visit has been cancelled.",
            )
        elif s["key"] is None:
            status, reason, message = (
                "no_answer",
                "No answer; preserve the reservation pending follow-up.",
                "No answer recorded.",
            )
        elif s["key"] not in ("1", "3"):
            status, reason, message = (
                "invalid_key",
                "Invalid key; no booking changes.",
                "Please press 1, 2 or 3.",
            )
        else:
            message = (
                "Please share the appliance problem, address landmark and preferred time slot."
            )
        answer = faq.answer(s["question"]) if s["question"] else None
        if answer and answer["handoff"] and status == "collecting":
            status, reason = "human_review", "Question is outside the approved FAQ."
            message = answer["answer"]
        return {
            "status": status,
            "reason": reason,
            "message": message,
            "faq": answer,
            "route": ["calling"],
        }

    def detail(s):
        try:
            d = Details.model_validate(extractor.invoke(s["text"]))
        except Exception:
            return {
                "status": "human_review",
                "reason": "Detail extraction failed; no slot changed.",
                "message": "I couldn't process those details. A human will follow up.",
                "route": s["route"] + ["detail"],
            }
        if d.intent == "opt_out":
            status, reason = "opted_out", "Customer withdrew call consent."
        elif d.urgent:
            status, reason = "human_review", "Urgent appliance safety concern."
        elif d.intent == "cancel":
            status, reason = "cancelled", "Customer corrected their earlier confirmation."
        elif d.ambiguous or not all((d.problem, d.landmark, d.preferred_slot)):
            status, reason = (
                "human_review",
                "Missing or ambiguous repair details; clarification required.",
            )
        else:
            status, reason = "ready", "Structured details are complete."
        return {
            "details": d.model_dump(mode="json"),
            "status": status,
            "reason": reason,
            "route": s["route"] + ["detail"],
        }

    def decision(s):
        result = {
            "status": "schedule_requested",
            "reason": "Allocate a compatible available slot atomically.",
            "message": "Your details are saved. Checking technician availability.",
            "route": s["route"] + ["decision"],
        }
        if allocate is not None:
            result["details"] = s["details"]
            allocate(result)
        return result

    def human(s):
        return {
            "message": (
                "Stop using the appliance. This needs urgent human review."
                if "Urgent" in s["reason"]
                else "This case needs a human. Your existing reservation is held for review."
            ),
            "route": s["route"] + ["human_handoff"],
        }

    graph = StateGraph(AgentState)
    for name, fn in (
        ("calling", calling),
        ("detail", detail),
        ("decision", decision),
        ("human_handoff", human),
    ):
        graph.add_node(name, fn)
    graph.add_edge(START, "calling")
    graph.add_conditional_edges(
        "calling",
        lambda s: (
            "detail"
            if s["status"] == "collecting"
            else "human_handoff"
            if s["status"] == "human_review"
            else END
        ),
        {"detail": "detail", "human_handoff": "human_handoff", END: END},
    )
    graph.add_conditional_edges(
        "detail",
        lambda s: (
            "decision"
            if s["status"] == "ready"
            else "human_handoff"
            if s["status"] == "human_review"
            else END
        ),
        {"decision": "decision", "human_handoff": "human_handoff", END: END},
    )
    graph.add_conditional_edges(
        "decision",
        lambda s: "human_handoff" if s["status"] == "human_review" else END,
        {"human_handoff": "human_handoff", END: END},
    )
    graph.add_edge("human_handoff", END)
    return graph.compile()
