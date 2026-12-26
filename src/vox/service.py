from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import delete, insert, select, update

from vox.graph import PROMPT, build_graph
from vox.models import CallRequest, Outcome
from vox.storage import (
    call_responses,
    customers,
    outbox,
    schedule,
    technicians,
    visits,
    waiting_list,
)


class ConflictError(Exception):
    pass


class VisitService:
    def __init__(self, database, extractor):
        self.database = database
        self.extractor = extractor

    def process(self, request: CallRequest) -> Outcome:
        payload = request.model_dump(mode="json")
        with self.database.transaction() as conn:
            previous = (
                conn.execute(
                    select(call_responses).where(call_responses.c.event_id == request.event_id)
                )
                .mappings()
                .first()
            )
            if previous:
                if previous["request"] != payload:
                    raise ConflictError("Event ID was already used with different content.")
                return Outcome.model_validate(previous["outcome"])
            visit = (
                conn.execute(select(visits).where(visits.c.id == request.visit_id))
                .mappings()
                .first()
            )
            if not visit:
                raise KeyError("Visit not found")
            customer = (
                conn.execute(select(customers).where(customers.c.id == visit["customer_id"]))
                .mappings()
                .one()
            )
            if customer["do_not_call"]:
                result = {
                    "status": "opted_out",
                    "reason": "Call suppressed by do-not-call preference.",
                    "message": "This customer must not be called.",
                    "route": ["consent_guard"],
                }
            elif visit["status"] in ("cancelled", "opted_out", "waitlisted"):
                raise ConflictError("This visit is not open for confirmation.")
            else:
                graph = build_graph(self.extractor, lambda s: self.allocate(conn, visit, s))
                result = graph.invoke(
                    {"key": request.key, "text": request.text, "question": request.question}
                )
            if result["status"] == "opted_out":
                conn.execute(
                    update(customers)
                    .where(customers.c.id == visit["customer_id"])
                    .values(do_not_call=True)
                )
            if result["status"] in ("cancelled", "opted_out"):
                # Opt-out alone is not cancellation: preserve the reservation for manual contact.
                if result["status"] == "cancelled":
                    freed = (
                        conn.execute(
                            select(schedule).where(schedule.c.visit_id == request.visit_id)
                        )
                        .mappings()
                        .first()
                    )
                    conn.execute(delete(schedule).where(schedule.c.visit_id == request.visit_id))
                    if freed:
                        self.fill_waitlist(conn, dict(freed))
                result["message"] = (
                    "Your visit is cancelled."
                    if result["status"] == "cancelled"
                    else "We will not call again. Your booking is held for manual review."
                )
            outcome = Outcome(
                visit_id=request.visit_id,
                event_id=request.event_id,
                **{
                    k: v
                    for k, v in result.items()
                    if k in Outcome.model_fields and k not in ("visit_id", "event_id")
                },
            )
            conn.execute(
                update(visits)
                .where(visits.c.id == request.visit_id)
                .values(
                    status=outcome.status,
                    reason=outcome.reason,
                    details=outcome.details.model_dump(mode="json")
                    if outcome.details
                    else visit["details"],
                )
            )
            conn.execute(
                insert(call_responses).values(
                    event_id=request.event_id,
                    visit_id=request.visit_id,
                    request=payload,
                    outcome=outcome.model_dump(mode="json"),
                )
            )
            document = {
                "visit_id": request.visit_id,
                "timestamp": datetime.now(UTC).isoformat(),
                "transcript": [
                    {"role": "agent", "text": PROMPT},
                    {
                        "role": "customer",
                        "text": request.text,
                        "key": request.key,
                        "question": request.question,
                    },
                    {"role": "agent", "text": outcome.message},
                ],
                "extracted_json": result.get("details"),
                "decision": outcome.model_dump(mode="json"),
                "human_handoff": outcome.status in ("human_review", "opted_out"),
            }
            conn.execute(
                insert(outbox).values(id=request.event_id, document=document, delivered=False)
            )
            return outcome

    def allocate(self, conn, visit, result):
        wanted = result["details"]["preferred_slot"]
        current = (
            conn.execute(select(schedule).where(schedule.c.visit_id == visit["id"]))
            .mappings()
            .first()
        )
        occupied = (
            conn.execute(
                select(schedule).where(
                    schedule.c.service_date == visit["service_date"],
                    schedule.c.slot == wanted,
                    schedule.c.visit_id != visit["id"],
                )
            )
            .mappings()
            .all()
        )
        busy = {r["technician_id"] for r in occupied}
        eligible = [
            t
            for t in conn.execute(select(technicians).order_by(technicians.c.id)).mappings()
            if visit["appliance"] in t["skills"] and t["id"] not in busy
        ]
        if not eligible:
            result.update(
                status="human_review",
                reason="Requested slot is full; original reservation retained.",
                message="That slot is full. A human will help find another time.",
            )
            return
        tech = next(
            (t for t in eligible if current and t["id"] == current["technician_id"]), eligible[0]
        )
        conn.execute(delete(schedule).where(schedule.c.visit_id == visit["id"]))
        conn.execute(
            insert(schedule).values(
                visit_id=visit["id"],
                technician_id=tech["id"],
                service_date=visit["service_date"],
                slot=wanted,
            )
        )
        result.update(
            status="confirmed",
            reason=f"{tech['name']} has the skill and an available {wanted} slot.",
            message=f"Your visit is confirmed for {wanted}.",
        )
        if current and (current["slot"] != wanted or current["technician_id"] != tech["id"]):
            self.fill_waitlist(conn, dict(current))

    def fill_waitlist(self, conn, freed):
        tech = (
            conn.execute(select(technicians).where(technicians.c.id == freed["technician_id"]))
            .mappings()
            .one()
        )
        candidates = (
            conn.execute(
                select(
                    waiting_list, visits.c.appliance, visits.c.service_date, customers.c.do_not_call
                )
                .join(visits, waiting_list.c.visit_id == visits.c.id)
                .join(customers, visits.c.customer_id == customers.c.id)
                .order_by(waiting_list.c.position)
            )
            .mappings()
            .all()
        )
        for candidate in candidates:
            if (
                candidate["preconsented"]
                and not candidate["do_not_call"]
                and candidate["service_date"] == freed["service_date"]
                and candidate["appliance"] in tech["skills"]
                and freed["slot"] in candidate["available_slots"]
            ):
                vid = candidate["visit_id"]
                conn.execute(insert(schedule).values(**{**freed, "visit_id": vid}))
                conn.execute(delete(waiting_list).where(waiting_list.c.visit_id == vid))
                reason = (
                    "Earliest compatible, pre-consented waiting-list customer filled a freed slot."
                )
                conn.execute(
                    update(visits)
                    .where(visits.c.id == vid)
                    .values(status="confirmed", reason=reason)
                )
                conn.execute(
                    insert(outbox).values(
                        id=str(uuid4()),
                        delivered=False,
                        document={
                            "visit_id": vid,
                            "timestamp": datetime.now(UTC).isoformat(),
                            "decision": {"status": "confirmed", "reason": reason},
                            "human_handoff": False,
                            "source": "waiting_list",
                        },
                    )
                )
                return

    def review(self, visit_id, action, note):
        with self.database.transaction() as conn:
            visit = conn.execute(select(visits).where(visits.c.id == visit_id)).mappings().first()
            if not visit:
                raise KeyError("Visit not found")
            if visit["status"] not in ("human_review", "opted_out"):
                raise ConflictError("Visit is not awaiting human review.")
            if action == "cancel":
                freed = (
                    conn.execute(select(schedule).where(schedule.c.visit_id == visit_id))
                    .mappings()
                    .first()
                )
                conn.execute(delete(schedule).where(schedule.c.visit_id == visit_id))
                if freed:
                    self.fill_waitlist(conn, dict(freed))
            status = "cancelled" if action == "cancel" else visit["status"]
            conn.execute(
                update(visits)
                .where(visits.c.id == visit_id)
                .values(status=status, reason=f"Human review: {note}")
            )
            conn.execute(
                insert(outbox).values(
                    id=str(uuid4()),
                    delivered=False,
                    document={
                        "visit_id": visit_id,
                        "timestamp": datetime.now(UTC).isoformat(),
                        "human_handoff": True,
                        "source": "human_review",
                        "action": action,
                        "note": note,
                    },
                )
            )
            return {"visit_id": visit_id, "status": status}
