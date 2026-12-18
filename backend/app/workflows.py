import hashlib
import secrets
import uuid
from datetime import timedelta

from fastapi import Query, Request

from .db import (
    add,
    creds,
    edit,
    env,
    flows,
    hooks,
    now,
    one,
    rows,
    s,
    schedules,
    utc,
    versions,
)
from .graph import Graph, check, following, providers, validate
from .security import DB, Workspace, api, require, unseal


def owned(db, w, id, lock=False):
    return require(
        one(
            db,
            flows,
            flows.c.id == id,
            flows.c.workspace_id == w.workspace_id,
            flows.c.deleted_at.is_(None),
            lock=lock,
        )
    )


def version(db, f, id=None):
    return require(
        one(
            db,
            versions,
            versions.c.id == (id or f.current_version_id),
            versions.c.workflow_id == f.id,
        )
    )


def credential(db, wid, n):
    cid = n.data.config.get("credentialId")
    if not cid:
        if n.type == "ai_agent":
            check(env("OPENAI_API_KEY"), "Connect an OpenAI credential")
        return ""
    uuid.UUID(cid)
    c = one(db, creds, creds.c.id == cid, creds.c.workspace_id == wid)
    check(c and c.provider in providers.get(n.type, []), "Select a compatible workspace credential")
    edit(db, creds, c.id, last_used_at=now())
    return unseal(c.encrypted_data)


def ready(db, wid, g):
    nodes, _ = validate(g)
    for n in nodes:
        credential(db, wid, n)
    return nodes[0]


def save(db, w, g, f=None):
    validate(g, False)
    if not f:
        f = add(
            db,
            flows,
            name=g.name,
            workspace_id=w.workspace_id,
            created_by=w.user_id,
            status="inactive",
        )
    num = version(db, f).version_number + 1 if f.current_version_id else 1
    v = add(
        db,
        versions,
        workflow_id=f.id,
        version_number=num,
        schema_version=1,
        definition_json=g.model_dump(),
        viewport_json=g.viewport,
        created_by=w.user_id,
    )
    return edit(db, flows, f.id, current_version_id=v.id, name=g.name, description=g.description)


@api.get("/workflows")
def listing(
    q: str = "",
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    w=Workspace,
    db=DB,
):
    return (
        db.execute(
            s.select(flows)
            .where(
                flows.c.workspace_id == w.workspace_id,
                flows.c.deleted_at.is_(None),
                flows.c.name.ilike("%" + q + "%"),
            )
            .order_by(flows.c.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .mappings()
        .all()
    )


@api.post("/workflows")
@api.post("/workflows/import")
def create(data: Graph, w=Workspace, db=DB):
    return save(db, w, data)


@api.patch("/workflows/{id}")
@api.post("/workflows/{id}/versions")
def update(id: str, data: Graph, base: str = "", w=Workspace, db=DB):
    f = owned(db, w, id, True)
    require(
        not base or base == f.current_version_id,
        "Newer revision exists. Export your edits before reloading.",
        409,
    )
    return save(db, w, data, f)


@api.post("/workflows/{id}/restore/{vid}")
def restore(id: str, vid: str, w=Workspace, db=DB):
    f = owned(db, w, id, True)
    return save(db, w, Graph(**version(db, f, vid).definition_json), f)


@api.get("/workflows/{id}/versions")
def revisions(id: str, w=Workspace, db=DB):
    f = owned(db, w, id)
    return rows(db, versions, versions.c.workflow_id == f.id)


@api.get("/workflows/{id}/export")
def export(id: str, w=Workspace, db=DB):
    return version(db, owned(db, w, id)).definition_json


@api.post("/workflows/{id}/duplicate")
def duplicate(id: str, w=Workspace, db=DB):
    g = Graph(**export(id, w, db))
    g.name = g.name[:110] + " copy"
    return save(db, w, g)


@api.post("/workflows/{id}/validate")
def verify(id: str, w=Workspace, db=DB):
    ready(db, w.workspace_id, Graph(**export(id, w, db)))
    return {"valid": True}


@api.get("/nodes")
def nodes(w=Workspace):
    from .graph import registry

    return registry


@api.get("/nodes/{kind}/schema")
def schema(kind: str, w=Workspace):
    from .graph import registry

    return require(registry.get(kind))


def stop(db, id):
    for t in [hooks, schedules]:
        db.execute(t.update().where(t.c.workflow_id == id).values(is_active=False))


@api.post("/workflows/{id}/deactivate")
def deactivate(id: str, w=Workspace, db=DB):
    f = owned(db, w, id, True)
    stop(db, id)
    return edit(db, flows, f.id, status="inactive")


@api.delete("/workflows/{id}")
def archive(id: str, w=Workspace, db=DB):
    deactivate(id, w, db)
    return edit(db, flows, id, deleted_at=now())


@api.post("/workflows/{id}/activate")
@api.post("/workflows/{id}/listen")
def publish(id: str, request: Request, w=Workspace, db=DB):
    test = request.url.path.endswith("/listen")
    f = owned(db, w, id, True)
    g = Graph(**version(db, f).definition_json)
    n = ready(db, w.workspace_id, g)
    c = n.data.config
    if not test:
        stop(db, id)
    if n.type in {"webhook_trigger", "form_trigger"}:
        node = "test" if test else "live"
        if n.type == "form_trigger":
            node = "form-test" if test else "form"
        old = one(db, hooks, hooks.c.workflow_id == id, hooks.c.node_id == node)
        secret = credential(db, w.workspace_id, n)
        values = {
            "version_id": f.current_version_id,
            "is_active": True,
            "expires": now() + timedelta(minutes=c.get("listenerMinutes", 5)) if test else None,
            "http_method": c.get("method", "POST"),
            "authentication_type": "secret" if secret else "none",
            "secret_hash": hashlib.sha256(secret.encode()).hexdigest() if secret else None,
        }
        if old:
            edit(db, hooks, old.id, **values)
        else:
            add(
                db,
                hooks,
                workflow_id=id,
                node_id=node,
                endpoint_identifier=secrets.token_urlsafe(32),
                **values,
            )
        if test:
            return {"listening": True}
    elif test:
        raise ValueError("Choose a webhook trigger")
    elif n.type in {"schedule_trigger", "gmail_trigger"}:
        cursor = None
        if n.type == "gmail_trigger":
            from .gmail import baseline

            cursor = baseline(credential(db, w.workspace_id, n))
            c = {"cron": "* * * * *", "timezone": "UTC"}
        nxt = following(c)
        check(nxt, "Schedule has ended")
        old = one(db, schedules, schedules.c.workflow_id == id, schedules.c.node_id == n.id)
        values = {
            "cursor": cursor,
            "last_error": None,
            "cron_expression": c["cron"],
            "timezone": c["timezone"],
            "next_run_at": nxt,
            "is_active": True,
        }
        if old:
            edit(db, schedules, old.id, **values)
        else:
            add(db, schedules, workflow_id=id, node_id=n.id, **values)
    return edit(db, flows, id, published_version_id=f.current_version_id, status="active")


@api.get("/workflows/{id}")
def detail(id: str, w=Workspace, db=DB):
    f = owned(db, w, id)
    links = {
        h.node_id: (
            (env("FRONTEND_URL") or "http://localhost:3000").rstrip("/")
            + "/"
            + h.node_id
            + "/"
            + h.endpoint_identifier
        )
        if h.node_id.startswith("form")
        else (env("WEBHOOK_BASE_URL") or "http://localhost:8000/api/v1/webhooks")
        + "/"
        + h.endpoint_identifier
        for h in rows(db, hooks, hooks.c.workflow_id == id, hooks.c.is_active.is_(True))
        if not h.expires or utc(h.expires) > now()
    }
    return dict(
        f,
        graph=version(db, f).definition_json,
        links=links if w.role != "viewer" else {},
        schedule=one(db, schedules, schedules.c.workflow_id == id, schedules.c.is_active.is_(True)),
    )
