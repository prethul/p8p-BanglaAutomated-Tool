import asyncio

from fastapi import HTTPException
from pydantic import UUID4, BaseModel, StrictBool

from .db import Session, edit, flows, hooks, now, one, rows, runs, tasks, utc
from .engine import enqueue
from .form_schema import DEFAULT, elements
from .security import DB, Workspace, api, require
from .workflows import owned, version


def published(db, endpoint):
    h = require(
        one(
            db,
            hooks,
            hooks.c.endpoint_identifier == endpoint,
            hooks.c.node_id.in_(["form", "form-test"]),
            hooks.c.is_active.is_(True),
        ),
        "Form unavailable",
    )
    f = require(
        one(db, flows, flows.c.id == h.workflow_id, flows.c.deleted_at.is_(None), lock=True)
    )
    require(
        (h.expires and utc(h.expires) > now())
        if h.node_id == "form-test"
        else f.status == "active" and f.published_version_id == h.version_id,
        "Form unavailable",
    )
    g = version(db, f, h.version_id).definition_json
    c = DEFAULT | next(n for n in g["nodes"] if n["type"] == "form_trigger")["data"]["config"]
    return f, h, c


@api.post("/workflows/{id}/stop-listening")
def stop(id: str, w=Workspace, db=DB):
    owned(db, w, id, True)
    db.execute(
        hooks.update()
        .where(hooks.c.workflow_id == id, hooks.c.node_id == "form-test")
        .values(is_active=False)
    )
    return {"ok": True}


@api.get("/forms/{endpoint}")
def form(endpoint: str, db=DB):
    _, h, c = published(db, endpoint)
    return {k: c[k] for k in DEFAULT} | {"mode": h.node_id}


class Payload(BaseModel):
    values: dict
    submissionId: UUID4
    website: str = ""


@api.post("/forms/{endpoint}", status_code=202)
async def submit(endpoint: str, data: Payload, db=DB):
    f, h, c = published(db, endpoint)
    fields = elements(c)
    if data.website or set(data.values) - {x.key for x in fields}:
        raise ValueError("Invalid submission")
    values = {
        x.key: x.value(data.values.get(x.key, False if x.type == "checkbox" else ""))
        for x in fields
    }
    mode = "test" if h.expires else "production"
    values.update(formMode=mode, submittedAt=now().isoformat())
    r = enqueue(db, f, "form-" + mode, values, h.version_id, str(data.submissionId))
    db.commit()
    if c["responseMode"] == "finished":
        for _ in range(50):
            with Session() as lookup:
                status = one(lookup, runs, runs.c.id == r.id).status
            if status == "succeeded":
                break
            if status in ["failed", "cancelled"]:
                raise HTTPException(409, c["errorMessage"])
            await asyncio.sleep(0.3)
        else:
            return {"message": "Submission accepted. The workflow is still processing."}
    return {"message": c["successMessage"]}


@api.get("/tasks")
def list_tasks(done: bool = False, offset: int = 0, w=Workspace, db=DB):
    return rows(
        db,
        tasks,
        tasks.c.workspace_id == w.workspace_id,
        tasks.c.done == done,
        limit=50,
        offset=max(0, offset),
    )


class TaskState(BaseModel):
    done: StrictBool


@api.patch("/tasks/{id}")
def update_task(id: str, data: TaskState, w=Workspace, db=DB):
    row = require(one(db, tasks, tasks.c.workspace_id == w.workspace_id, tasks.c.id == id))
    return edit(db, tasks, row.id, done=data.done)
