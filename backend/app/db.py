import os
import uuid
from datetime import UTC, datetime
from pathlib import Path

import sqlalchemy as s
from dotenv import load_dotenv
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import sessionmaker

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
env = os.getenv
prod = env("APP_ENV", "development") != "development"
default_db = Path(__file__).resolve().parents[1] / "pilot.db"
database_url = env("DATABASE_URL") or s.engine.URL.create(
    "sqlite", database=str(default_db)
).render_as_string(hide_password=False)
parsed_url = s.engine.make_url(database_url)
if (
    parsed_url.drivername.startswith("sqlite")
    and parsed_url.database not in (None, "", ":memory:")
    and not parsed_url.database.startswith("file:")
    and not Path(parsed_url.database).is_absolute()
):
    parsed_url = parsed_url.set(
        database=str((Path(__file__).resolve().parents[1] / parsed_url.database).resolve())
    )
url = parsed_url.render_as_string(hide_password=False)
engine = s.create_engine(url, pool_pre_ping=True)
if url.startswith("sqlite"):

    @s.event.listens_for(engine, "connect")
    def configure(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA journal_mode=WAL")


Session = sessionmaker(engine)


@s.event.listens_for(Session, "after_begin")
def bind_scope(session, transaction, connection):
    if connection.dialect.name == "postgresql":
        if env("DB_RUNTIME_ROLE") == "flowpilot_runtime":
            connection.exec_driver_sql("SET LOCAL ROLE flowpilot_runtime")
        connection.execute(
            s.text("select set_config('flowpilot.scope',:wid,true)"),
            {"wid": session.info.get("wid", "system")},
        )


def bind_workspace(db, wid):
    db.info["wid"] = wid
    if db.bind.dialect.name == "postgresql":
        db.execute(s.text("select set_config('flowpilot.scope',:wid,true)"), {"wid": wid})


meta = s.MetaData()
uid = s.Uuid(as_uuid=False)
js = s.JSON().with_variant(JSONB(), "postgresql")
dt = s.DateTime(timezone=True)


def now():
    return datetime.now(UTC)


def new():
    return str(uuid.uuid4())


def table(tablename, **fields):
    cols = [
        s.Column("id", uid, primary_key=True, default=new),
        s.Column("created_at", dt, default=now, nullable=False, index=True),
    ]
    for k, t in fields.items():
        if isinstance(t, str):
            cols.append(s.Column(k, uid, s.ForeignKey(t + ".id"), index=True, nullable=False))
        elif isinstance(t, s.Column):
            t.name = k
            cols.append(t)
        else:
            cols.append(s.Column(k, t))
    return s.Table(tablename, meta, *cols)


def unique():
    return s.Column(s.String, unique=True, nullable=False)


def updated():
    return s.Column(dt, default=now, onupdate=now)


users = table(
    "users",
    auth_user_id=unique(),
    email=unique(),
    password=s.String,
    full_name=s.String,
    avatar_url=s.String,
    timezone=s.String,
    goal=s.String,
    updated_at=updated(),
)
spaces = table("workspaces", name=s.String, owner_id="users", updated_at=updated())
members = table("workspace_members", workspace_id="workspaces", user_id="users", role=s.String)
flows = table(
    "workflows",
    workspace_id="workspaces",
    name=s.String,
    description=s.String,
    status=s.String,
    current_version_id=uid,
    published_version_id=uid,
    created_by="users",
    updated_at=updated(),
    deleted_at=dt,
)
versions = table(
    "workflow_versions",
    workflow_id="workflows",
    version_number=s.Integer,
    schema_version=s.Integer,
    definition_json=js,
    viewport_json=js,
    created_by="users",
)
runs = table(
    "executions",
    workspace_id="workspaces",
    workflow_id="workflows",
    workflow_version_id="workflow_versions",
    trigger_type=s.String,
    status=s.Column(s.String, index=True),
    input_data=js,
    output_data=js,
    error_message=s.String,
    idempotency_key=s.Column(s.String, unique=True),
    started_at=dt,
    finished_at=dt,
    duration_ms=s.Integer,
)
steps = table(
    "execution_steps",
    execution_id="executions",
    node_id=s.String,
    node_type=s.String,
    status=s.String,
    input_data=js,
    output_data=js,
    error_message=s.String,
    retry_count=s.Integer,
    started_at=dt,
    finished_at=dt,
    duration_ms=s.Integer,
)
creds = table(
    "credentials",
    workspace_id="workspaces",
    name=s.String,
    provider=s.String,
    encrypted_data=s.String,
    encryption_key_version=s.Integer,
    created_by="users",
    updated_at=updated(),
    last_used_at=dt,
)
hooks = table(
    "webhooks",
    workflow_id="workflows",
    node_id=s.String,
    endpoint_identifier=unique(),
    http_method=s.String,
    authentication_type=s.String,
    secret_hash=s.String,
    is_active=s.Boolean,
    expires=dt,
    version_id="workflow_versions",
)
schedules = table(
    "schedules",
    workflow_id="workflows",
    node_id=s.String,
    cursor=s.String,
    last_error=s.String,
    cron_expression=s.String,
    timezone=s.String,
    next_run_at=s.Column(dt, index=True),
    last_run_at=dt,
    is_active=s.Boolean,
)
tasks=table("tasks",workspace_id="workspaces",execution_id="executions",node_id=s.String,title=s.String,details=s.String,priority=s.String,done=s.Boolean)
s.UniqueConstraint(tasks.c.execution_id,tasks.c.node_id)
templates = table(
    "workflow_templates",
    name=s.String,
    description=s.String,
    category=s.String,
    definition_json=js,
    is_public=s.Boolean,
)
usage = table(
    "usage_logs",
    workspace_id="workspaces",
    user_id="users",
    execution_id=uid,
    resource_type=s.String,
    quantity=s.Integer,
    provider=s.String,
    model=s.String,
)
audit = table(
    "audit_logs",
    workspace_id="workspaces",
    user_id="users",
    action=s.String,
    resource_type=s.String,
    resource_id=uid,
    metadata=js,
)
history = table(
    "ai_generation_history",
    workspace_id="workspaces",
    user_id="users",
    prompt=s.String,
    generated_workflow=js,
    status=s.String,
)
events = table(
    "execution_events",
    execution_id="executions",
    sequence_number=s.Integer,
    event_type=s.String,
    payload=js,
)
oauth = table("oauth_states", workspace_id="workspaces", user_id="users", digest=unique())
for t, a, b in [
    (members, "workspace_id", "user_id"),
    (versions, "workflow_id", "version_number"),
    (events, "execution_id", "sequence_number"),
    (steps, "execution_id", "node_id"),
]:
    s.UniqueConstraint(t.c[a], t.c[b])
s.CheckConstraint(members.c.role.in_(["owner", "admin", "editor", "viewer"]))
for t in [hooks, schedules]:
    s.UniqueConstraint(t.c.workflow_id, t.c.node_id)


def rows(db, t, *where, limit=100, offset=0):
    return (
        db.execute(
            s.select(t).where(*where).order_by(t.c.created_at.desc()).limit(limit).offset(offset)
        )
        .mappings()
        .all()
    )


def one(db, t, *where, lock=False):
    q = s.select(t).where(*where)
    return db.execute(q.with_for_update() if lock else q).mappings().first()


def add(db, t, **values):
    return db.execute(t.insert().values(**values).returning(t)).mappings().one()


def edit(db, t, id, **values):
    return db.execute(t.update().where(t.c.id == id).values(**values).returning(t)).mappings().one()


def utc(v):
    return v.replace(tzinfo=UTC) if v.tzinfo is None else v.astimezone(UTC)
