"""Relational authority plus a retryable outbox for MongoDB audit documents."""

from contextlib import contextmanager
from datetime import date, timedelta
from threading import RLock

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    Date,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    create_engine,
    event,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.pool import StaticPool

from vox.models import Slot

metadata = MetaData()
customers = Table(
    "customers",
    metadata,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("phone", String, nullable=False),
    Column("do_not_call", Boolean, nullable=False),
)
technicians = Table(
    "technicians",
    metadata,
    Column("id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("skills", JSON, nullable=False),
)
visits = Table(
    "visits",
    metadata,
    Column("id", String, primary_key=True),
    Column("customer_id", ForeignKey("customers.id"), nullable=False),
    Column("service_date", Date, nullable=False),
    Column("appliance", String, nullable=False),
    Column("status", String, nullable=False),
    Column("details", JSON),
    Column("reason", String, nullable=False),
)
schedule = Table(
    "schedule",
    metadata,
    Column("visit_id", ForeignKey("visits.id"), primary_key=True),
    Column("technician_id", ForeignKey("technicians.id"), nullable=False),
    Column("service_date", Date, nullable=False),
    Column("slot", String, nullable=False),
    UniqueConstraint("technician_id", "service_date", "slot", name="uq_technician_slot"),
)
waiting_list = Table(
    "waiting_list",
    metadata,
    Column("visit_id", ForeignKey("visits.id"), primary_key=True),
    Column("position", Integer, nullable=False),
    Column("available_slots", JSON, nullable=False),
    Column("preconsented", Boolean, nullable=False),
)
call_responses = Table(
    "call_responses",
    metadata,
    Column("event_id", String, primary_key=True),
    Column("visit_id", ForeignKey("visits.id"), nullable=False),
    Column("request", JSON, nullable=False),
    Column("outcome", JSON, nullable=False),
)
outbox = Table(
    "audit_outbox",
    metadata,
    Column("id", String, primary_key=True),
    Column("document", JSON, nullable=False),
    Column("delivered", Boolean, nullable=False, default=False),
)


class Database:
    def __init__(self, url: str):
        kwargs = {}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
            if ":memory:" in url:
                kwargs["poolclass"] = StaticPool
        self.engine = create_engine(url, pool_pre_ping=True, **kwargs)
        if self.engine.dialect.name == "sqlite":

            @event.listens_for(self.engine, "connect")
            def sqlite_config(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute("PRAGMA busy_timeout=10000")

        self.lock = RLock()

    def initialize(self):
        metadata.create_all(self.engine)

    @contextmanager
    def transaction(self):
        # PostgreSQL coordinates all API workers. SQLite demo uses one process only.
        with self.lock, self.engine.begin() as conn:
            if self.engine.dialect.name == "postgresql":
                conn.execute(text("SELECT pg_advisory_xact_lock(781029)"))
            yield conn

    def seed(self, service_date: date | None = None):
        tomorrow = service_date or date.today() + timedelta(days=1)
        with self.transaction() as conn:
            if conn.execute(select(customers.c.id).limit(1)).first():
                return
            names = [
                "Asha",
                "Ravi",
                "Meera",
                "Kabir",
                "Priya",
                "Arjun",
                "Neha",
                "Isha",
                "Vikram",
                "Sana",
                "Dev",
                "Tara",
                "Rohan",
                "Anaya",
            ]
            conn.execute(
                insert(customers),
                [
                    {"id": f"C{i:03}", "name": n, "phone": f"MOCK-{i:04}", "do_not_call": False}
                    for i, n in enumerate(names, 1)
                ],
            )
            conn.execute(
                insert(technicians),
                [
                    {"id": f"T{i}", "name": n, "skills": ["refrigerator", "washing_machine", "ac"]}
                    for i, n in enumerate(["Anil", "Fatima", "Karthik"], 1)
                ],
            )
            for i in range(1, 15):
                vid = f"V{i:03}"
                conn.execute(
                    insert(visits).values(
                        id=vid,
                        customer_id=f"C{i:03}",
                        service_date=tomorrow,
                        appliance=["refrigerator", "washing_machine", "ac"][(i - 1) % 3],
                        status="booked" if i <= 10 else "waitlisted",
                        details=None,
                        reason="Original reservation awaiting confirmation."
                        if i <= 10
                        else "Waiting for a compatible cancellation.",
                    )
                )
                if i <= 10:
                    conn.execute(
                        insert(schedule).values(
                            visit_id=vid,
                            technician_id=f"T{(i - 1) % 3 + 1}",
                            service_date=tomorrow,
                            slot=list(Slot)[(i - 1) // 3].value,
                        )
                    )
                else:
                    conn.execute(
                        insert(waiting_list).values(
                            visit_id=vid,
                            position=i - 10,
                            available_slots=[s.value for s in Slot],
                            preconsented=True,
                        )
                    )

    def snapshot(self):
        with self.transaction() as conn:
            tables = (customers, technicians, visits, schedule, waiting_list, call_responses)
            result = {t.name: [dict(r) for r in conn.execute(select(t)).mappings()] for t in tables}
            result["audit_pending"] = len(
                conn.execute(select(outbox.c.id).where(outbox.c.delivered.is_(False))).all()
            )
            result["activity"] = sorted(
                [dict(row) for row in conn.execute(select(outbox)).mappings()],
                key=lambda row: (row["document"].get("timestamp", ""), row["id"]),
                reverse=True,
            )
            return result

    def flush_audit(self, mongo_url: str):
        if not mongo_url:
            return 0
        from pymongo import MongoClient

        delivered = 0
        # Stable _id makes retries safe if Mongo succeeds before the SQL acknowledgement.
        with MongoClient(mongo_url, serverSelectionTimeoutMS=2000) as client:
            with self.transaction() as conn:
                rows = conn.execute(select(outbox).where(outbox.c.delivered.is_(False))).mappings()
                for row in rows:
                    client.vox.audit.replace_one(
                        {"_id": row["id"]}, {"_id": row["id"], **row["document"]}, upsert=True
                    )
                    conn.execute(
                        update(outbox).where(outbox.c.id == row["id"]).values(delivered=True)
                    )
                    delivered += 1
        return delivered
