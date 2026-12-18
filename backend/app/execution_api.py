import asyncio
import hashlib
import json
import secrets
from datetime import timedelta

from fastapi import Query, Request, WebSocket

from .db import (
    Session,
    bind_workspace,
    env,
    events,
    flows,
    hooks,
    members,
    now,
    one,
    rows,
    runs,
    s,
    steps,
    usage,
    utc,
)
from .engine import enqueue, finish, perform, run_state, safe_retry
from .graph import Graph, Node, check, validate
from .security import DB, Workspace, api, clean, identity, require
from .workflows import credential, owned, version


@api.post("/workflows/{id}/execute", status_code=202)
def start(id: str, data: dict | None = None, w=Workspace, db=DB):
    data = data or {}
    return enqueue(
        db, owned(db, w, id, True), "test" if data.get("test") else "manual", data.get("input", {})
    )


@api.post("/nodes/{kind}/test")
def test(kind: str, data: dict, w=Workspace, db=DB):
    from .db import creds, new

    n = Node.model_validate(data["node"])
    check(n.type == kind, "Node type mismatch")
    g = Graph(name="Test", nodes=[n])
    if not kind.endswith("_trigger"):
        g = Graph.model_validate(
            {
                "name": "Test",
                "nodes": [
                    {
                        "id": "root",
                        "position": {"x": 0, "y": 0},
                        "type": "manual_trigger",
                        "data": {"label": "Test", "config": {}},
                    },
                    n,
                ],
                "edges": [{"id": "e", "source": "root", "target": n.id}],
            }
        )
    validate(g)
    secret = credential(db, w.workspace_id, n)
    provider = (
        one(db, creds, creds.c.id == n.data.config["credentialId"]).provider if secret else ""
    )
    ctx = {
        "execution": {"id": new(), "timestamp": now().isoformat()},
        "input": data.get("input", {}),
        "trigger": data.get("input", {}),
        "test": True,
    }
    from .graph import resolve

    c = n.data.config if kind.endswith("_trigger") else resolve(n.data.config, ctx)
    return clean(perform(n, c, secret, provider, ctx), [secret])


@api.get("/executions")
def listing(
    status: str = "",
    workflow_id: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    w=Workspace,
    db=DB,
):
    q = (
        s.select(
            runs.c.id,
            runs.c.status,
            runs.c.trigger_type,
            runs.c.duration_ms,
            runs.c.created_at,
            flows.c.name,
            runs.c.workflow_id,
            runs.c.workflow_version_id,
        )
        .join(flows)
        .where(runs.c.workspace_id == w.workspace_id)
    )
    if status:
        q = q.where(runs.c.status == status)
    if workflow_id:
        q = q.where(runs.c.workflow_id == workflow_id)
    return (
        db.execute(q.order_by(runs.c.created_at.desc()).offset(offset).limit(limit))
        .mappings()
        .all()
    )


def get(db, w, id):
    return require(one(db, runs, runs.c.id == id, runs.c.workspace_id == w.workspace_id))


@api.get("/executions/{id}/steps")
def step_list(id: str, w=Workspace, db=DB):
    get(db, w, id)
    return rows(db, steps, steps.c.execution_id == id)[::-1]


@api.get("/executions/{id}")
def detail(id: str, w=Workspace, db=DB):
    return dict(get(db, w, id), steps=step_list(id, w, db))


@api.get("/executions/{id}/events")
def stream(id: str, after: int = 0, w=Workspace, db=DB):
    get(db, w, id)
    return (
        db.execute(
            s.select(events)
            .where(events.c.execution_id == id, events.c.sequence_number > after)
            .order_by(events.c.sequence_number)
            .limit(500)
        )
        .mappings()
        .all()
    )


@api.post("/executions/{id}/cancel")
def cancel(id: str, w=Workspace, db=DB):
    get(db, w, id)
    finish(db, run_state(db, id), "cancelled")
    return get(db, w, id)


@api.post("/executions/{id}/retry")
def retry(id: str, w=Workspace, db=DB):
    r = get(db, w, id)
    f = owned(db, w, r.workflow_id, True)
    check(
        r.status in ["failed", "cancelled"] and r.input_data is not None,
        "This execution cannot be retried",
    )
    g = Graph(**version(db, f, r.workflow_version_id).definition_json)
    check(
        all(
            n.type.endswith("_trigger") or n.type in ["ai_agent", "if_else"] or safe_retry(n)
            for n in g.nodes
        ),
        "Contains external writes. Check delivery before starting a new run.",
    )
    return enqueue(db, f, "retry", r.input_data, r.workflow_version_id)


@api.get("/webhooks/{endpoint}", status_code=202)
@api.post("/webhooks/{endpoint}", status_code=202)
async def webhook(endpoint: str, request: Request, db=DB):
    h = require(
        one(db, hooks, hooks.c.endpoint_identifier == endpoint, hooks.c.is_active.is_(True))
    )
    f = require(one(db, flows, flows.c.id == h.workflow_id, lock=True))
    h = require(one(db, hooks, hooks.c.id == h.id, hooks.c.is_active.is_(True)))
    require(
        h.node_id in {"test","live"} and h.http_method == request.method
        and (
            utc(h.expires) > now()
            if h.expires
            else f.status == "active" and f.published_version_id == h.version_id
        )
    )
    if h.secret_hash:
        require(
            secrets.compare_digest(
                h.secret_hash,
                hashlib.sha256(request.headers.get("x-webhook-secret", "").encode()).hexdigest(),
            ),
            "Invalid webhook secret",
            401,
        )
    body = await request.body()
    check(len(body) <= 128000, "Webhook payload too large")
    data = {
        "body": json.loads(body) if body else {},
        "headers": dict(request.headers),
        "query": dict(request.query_params),
    }
    r = enqueue(db, f, "webhook", data, h.version_id, request.headers.get("idempotency-key"))
    return {"id": r.id}


async def socket(ws: WebSocket, id: str):
    await ws.accept()
    pub = None
    try:
        auth = await asyncio.wait_for(ws.receive_json(), 5)
        with Session() as db:
            u = identity(db, auth["token"])
            r = require(one(db, runs, runs.c.id == id))
            w = require(
                one(
                    db, members, members.c.user_id == u.id, members.c.workspace_id == r.workspace_id
                )
            )
        after = int(auth.get("after", 0))
        if env("REDIS_URL"):
            from redis.asyncio import Redis

            pub = Redis.from_url(env("REDIS_URL")).pubsub()
            await pub.subscribe("run:" + id)
        for _ in range(1200):
            with Session() as db:
                bind_workspace(db, w.workspace_id)
                require(one(db, members, members.c.id == w.id))
                batch = stream(id, after, w, db)
            for item in batch:
                after = item.sequence_number
                await ws.send_json({"type": item.event_type, "seq": after, "data": item.payload})
                if item.event_type in [
                    "execution.completed",
                    "execution.failed",
                    "execution.cancelled",
                ]:
                    return
            if pub:
                await pub.get_message(timeout=1, ignore_subscribe_messages=True)
            else:
                await asyncio.sleep(0.35)
    except Exception:
        await ws.close(code=1008)
    finally:
        if pub:
            await pub.aclose()


@api.get("/analytics/overview")
def overview(w=Workspace, db=DB):
    def count(t, *where):
        return db.scalar(
            s.select(s.func.count())
            .select_from(t)
            .where(t.c.workspace_id == w.workspace_id, *where)
        )

    total = count(runs)
    return {
        "Workflows": count(flows, flows.c.deleted_at.is_(None)),
        "Active": count(flows, flows.c.status == "active"),
        "Executions": total,
        "Success rate": f"{count(runs, runs.c.status == 'succeeded') / total:.1%}"
        if total
        else "—",
    }


@api.get("/analytics/executions")
def timeline(w=Workspace, db=DB):
    day = s.func.date(runs.c.created_at)
    data = {}
    for d, status, count in db.execute(
        s.select(day, runs.c.status, s.func.count())
        .where(
            runs.c.workspace_id == w.workspace_id, runs.c.created_at >= now() - timedelta(days=14)
        )
        .group_by(day, runs.c.status)
        .order_by(day)
    ):
        data.setdefault(str(d), {"day": str(d)[5:], "succeeded": 0, "failed": 0})[status] = count
    return list(data.values())


@api.get("/analytics/usage")
def stats(w=Workspace, db=DB):
    return {"executions": 0, "tokens": 0} | dict(
        db.execute(
            s.select(usage.c.resource_type, s.func.sum(usage.c.quantity))
            .where(usage.c.workspace_id == w.workspace_id)
            .group_by(usage.c.resource_type)
        ).all()
    )
