import hashlib
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta

from celery import Celery
from redis import Redis

from .db import (
    Session,
    add,
    edit,
    env,
    events,
    flows,
    now,
    one,
    rows,
    runs,
    s,
    schedules,
    steps,
    usage,
    utc,
    versions,
)
from .graph import Graph, branch, check, following, resolve, validate
from .integrations import DeliveryError, request_public, sheets, telegram
from .security import clean
from .workflows import credential, ready, version

logger = logging.getLogger(__name__)
broker = env("REDIS_URL")
redis = Redis.from_url(broker, socket_timeout=2) if broker else None
celery = Celery(
    "pilot", broker=env("CELERY_BROKER_URL") or broker, backend=env("CELERY_RESULT_BACKEND") or None
)
celery.conf.update(
    beat_schedule={"scan": {"task": "app.engine.scan", "schedule": 15}},
    worker_prefetch_multiplier=1,
    task_ignore_result=True,
)
pool = ThreadPoolExecutor(4)
duration = int(env("MAX_WORKFLOW_DURATION", "300"))


def event(db, id, kind, **data):
    seq = (
        db.scalar(s.select(s.func.count()).select_from(events).where(events.c.execution_id == id))
        + 1
    )
    add(db, events, execution_id=id, sequence_number=seq, event_type=kind, payload=data)
    db.commit()
    if redis:
        try:
            redis.publish("run:" + id, str(seq))
        except Exception:
            logger.warning("Event notification unavailable")


def dispatch(id):
    if broker:
        try:
            execute.delay(id)
        except Exception:
            logger.warning("Job pending redispatch")
    else:
        pool.submit(execute.run, id)


def enqueue(db, f, kind, data, vid=None, key=None):
    v = version(db, f, vid)
    g = Graph(**v.definition_json)
    ready(db, f.workspace_id, g)
    if key:
        key = hashlib.sha256((f.id + kind + key).encode()).hexdigest()
        prev = one(db, runs, runs.c.idempotency_key == key)
        if prev:
            return prev
    r = add(
        db,
        runs,
        workflow_id=f.id,
        workspace_id=f.workspace_id,
        workflow_version_id=v.id,
        status="queued",
        trigger_type=kind,
        input_data=clean(data),
        idempotency_key=key,
    )
    add(
        db,
        usage,
        workspace_id=f.workspace_id,
        user_id=v.created_by,
        execution_id=r.id,
        resource_type="executions",
        quantity=1,
    )
    event(db, r.id, "execution.queued")
    dispatch(r.id)
    return r


def perform(n, c, secret, provider, ctx):
    match n.type:
        case "manual_trigger":
            return {
                **(c["test"] if ctx.get("test") and c["test"] else c["input"]),
                **ctx["input"],
                "execution": ctx["execution"],
            }
        case "schedule_trigger" | "webhook_trigger" | "form_trigger" | "gmail_trigger":
            return {**ctx["input"], "execution": ctx["execution"]}
        case "create_task":
            return {k: str(c[k])[:4000] for k in ("title", "details", "priority")}
        case "if_else":
            return {**ctx["input"], "matched": branch(c)}
        case "http_request":
            return request_public(c, secret, provider)
        case "telegram":
            return telegram(secret, c)
        case "google_sheets":
            return sheets(secret, c)
        case "ai_agent":
            from .ai import agent

            return agent(secret, c)
    raise ValueError("Unsupported node")


def run_state(db, id):
    if db.bind.dialect.name == "sqlite" and not db.in_transaction():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    return one(db, runs, runs.c.id == id, lock=True)


def elapsed(start):
    return int((now() - utc(start)).total_seconds() * 1000)


def finish(db, r, status, msg=None, output=None):
    if r.status not in ["running", "queued"]:
        return
    edit(
        db,
        runs,
        r.id,
        status=status,
        error_message=msg,
        finished_at=now(),
        duration_ms=elapsed(r.started_at or r.created_at),
        output_data=output,
    )
    if status != "succeeded":
        db.execute(
            steps.update()
            .where(steps.c.execution_id == r.id, steps.c.status == "running")
            .values(status="cancelled", finished_at=now())
        )
    event(db, r.id, "execution." + ("completed" if status == "succeeded" else status))


def safe_retry(n):
    c = n.data.config
    return (
        n.type == "http_request"
        and c["method"] == "GET"
        or n.type == "google_sheets"
        and c["operation"] in ["read_rows", "search_rows"]
    )


def step(r, n, ctx, skip, author):
    from .db import creds

    with Session() as db:
        state = run_state(db, r.id)
        if state.status != "running":
            return None
        check(elapsed(state.started_at) < duration * 1000, "Workflow time limit exceeded")
        st = add(
            db,
            steps,
            execution_id=r.id,
            node_id=n.id,
            node_type=n.type,
            input_data=ctx["input"],
            status="skipped" if skip else "running",
            started_at=now(),
            retry_count=0,
        )
        event(db, r.id, "node.skipped" if skip else "node.started", node=n.id)
        if skip:
            return None
        secret = ""
        try:
            raw = n.data.config
            c = {
                k: resolve(v, ctx)
                if k
                in [
                    "title",
                    "details",
                    "priority",
                    "url",
                    "query",
                    "headers",
                    "body",
                    "conditions",
                    "prompt",
                    "message",
                    "chatId",
                    "values",
                    "search",
                    "range",
                ]
                else v
                for k, v in raw.items()
            }
            if n.type == "ai_agent" and c.get("memory") and r.trigger_type == "manual":
                # Limit history to this node, workspace and immutable manual revision.
                prior = db.execute(
                    s.select(steps.c.input_data, steps.c.output_data)
                    .join(runs)
                    .where(
                        runs.c.workspace_id == r.workspace_id,
                        runs.c.workflow_version_id == r.workflow_version_id,
                        runs.c.trigger_type == "manual",
                        runs.c.status == "succeeded",
                        steps.c.node_id == n.id,
                        steps.c.status == "succeeded",
                        steps.c.output_data.is_not(None),
                    )
                    .order_by(steps.c.created_at.desc())
                    .limit(3)
                ).all()
                c["_history"] = [
                    {
                        "input": json.dumps(x, ensure_ascii=False)[:1200],
                        "answer": str(y.get("text", ""))[:1200],
                    }
                    for x, y in reversed(prior)
                ]
            secret = credential(db, r.workspace_id, n)
            provider = (
                one(db, creds, creds.c.id == raw["credentialId"]).provider
                if raw.get("credentialId")
                else ""
            )
            db.commit()
            for i in range(4):
                if run_state(db, r.id).status != "running":
                    return None
                db.commit()
                try:
                    out = clean(
                        perform(n, c, secret, provider, ctx), [secret, env("OPENAI_API_KEY")]
                    )
                    break
                except DeliveryError as exc:
                    if not safe_retry(n) or i >= raw.get("retries", 0):
                        raise
                    run_state(db, r.id)
                    edit(db, steps, st.id, retry_count=i + 1)
                    event(db, r.id, "node.retrying", node=n.id)
                    time.sleep(max(2**i, exc.delay))
            check(
                len(json.dumps(out, allow_nan=False))
                <= int(env("MAX_HTTP_RESPONSE_BYTES", "1000000")),
                "Step output too large",
            )
            if run_state(db, r.id).status != "running":
                return None
            check(elapsed(r.started_at) < duration * 1000, "Workflow time limit exceeded")
            if n.type == "create_task":
                from .db import tasks

                task = add(
                    db,
                    tasks,
                    workspace_id=r.workspace_id,
                    execution_id=r.id,
                    node_id=n.id,
                    done=False,
                    **out,
                )
                out["taskId"] = task.id
            if n.type == "ai_agent":
                add(
                    db,
                    usage,
                    workspace_id=r.workspace_id,
                    user_id=author,
                    execution_id=r.id,
                    resource_type="tokens",
                    provider="openai",
                    model=c["model"],
                    quantity=out["usageCount"],
                )
            edit(
                db,
                steps,
                st.id,
                status="succeeded",
                output_data=out,
                finished_at=now(),
                duration_ms=elapsed(st.started_at),
            )
            event(db, r.id, "node.completed", node=n.id)
            return out
        except Exception as exc:
            db.rollback()
            msg = (
                clean(str(exc), [secret])[:200]
                if type(exc) in [ValueError, DeliveryError]
                else "Check node parameters, credentials and provider availability"
            )
            if run_state(db, r.id).status == "running":
                edit(
                    db,
                    steps,
                    st.id,
                    status="failed",
                    finished_at=now(),
                    duration_ms=elapsed(st.started_at),
                    error_message=msg,
                )
                event(db, r.id, "node.failed", node=n.id)
            raise ValueError(n.data.label + " • " + msg) from None


@celery.task(time_limit=duration + 30)
def execute(id):
    with Session() as db:
        r = (
            db.execute(
                runs.update()
                .where(runs.c.id == id, runs.c.status == "queued")
                .values(status="running", started_at=now())
                .returning(runs)
            )
            .mappings()
            .first()
        )
        if not r:
            return
        event(db, id, "execution.started")
        try:
            v = one(db, versions, versions.c.id == r.workflow_version_id)
            order, parent = validate(Graph(**v.definition_json))
            db.commit()
            out = {}
            with ThreadPoolExecutor(4) as threads:
                while order:
                    jobs = {}
                    for n in list(order):
                        e = parent.get(n.id)
                        if e and e.source not in out:
                            continue
                        prev = out[e.source] if e else r.input_data
                        skip = e and (
                            prev is None
                            or e.sourceHandle
                            and e.sourceHandle != str(prev["matched"]).lower()
                        )
                        ancestors = {}
                        p = e
                        while p:
                            ancestors[p.source] = {"output": out[p.source]}
                            p = parent.get(p.source)
                        ctx = {
                            "nodes": ancestors,
                            "input": prev or {},
                            "trigger": next(iter(out.values()), {}),
                            "execution": {"id": id, "timestamp": utc(r.started_at).isoformat()},
                            "test": r.trigger_type == "test",
                        }
                        jobs[threads.submit(step, r, n, ctx, skip, v.created_by)] = n.id
                        order.remove(n)
                    for job in as_completed(jobs):
                        out[jobs[job]] = job.result()
            leaves = {e.source for e in parent.values()}
            finish(
                db,
                run_state(db, id),
                "succeeded",
                output={k: v for k, v in out.items() if k not in leaves and v is not None},
            )
        except Exception as exc:
            db.rollback()
            finish(
                db,
                run_state(db, id),
                "failed",
                str(exc)[:300]
                if type(exc) is ValueError
                else "Execution stopped. Review the node configuration.",
            )


@celery.task
def scan():
    with Session() as db:
        for item in rows(
            db, schedules, schedules.c.is_active.is_(True), schedules.c.next_run_at <= now()
        ):
            try:
                f = one(db, flows, flows.c.id == item.workflow_id, lock=True)
                sc = one(db, schedules, schedules.c.id == item.id, lock=True)
                if not sc.is_active or utc(sc.next_run_at) > now() or f.status != "active":
                    db.rollback()
                    continue
                g = Graph(**version(db, f, f.published_version_id).definition_json)
                trigger = validate(g)[0][0]
                if trigger.type == "gmail_trigger":
                    from .gmail import changes

                    messages, cursor = changes(
                        credential(db, f.workspace_id, trigger), sc.cursor, trigger.data.config
                    )
                    for message in messages:
                        current = one(db, flows, flows.c.id == f.id, lock=True)
                        if (
                            current.status != "active"
                            or current.published_version_id != f.published_version_id
                        ):
                            break
                        enqueue(
                            db,
                            current,
                            "gmail",
                            message,
                            f.published_version_id,
                            trigger.data.config["credentialId"] + ":" + message["messageId"],
                        )
                    current = one(db, flows, flows.c.id == f.id, lock=True)
                    if (
                        current.status == "active"
                        and current.published_version_id == f.published_version_id
                    ):
                        edit(
                            db,
                            schedules,
                            item.id,
                            cursor=cursor,
                            last_error=None,
                            next_run_at=now() + timedelta(minutes=1),
                            last_run_at=now(),
                        )
                    db.commit()
                    continue
                nxt = following(trigger.data.config)
                edit(
                    db, schedules, item.id, next_run_at=nxt, last_run_at=now(), is_active=bool(nxt)
                )
                enqueue(db, f, "schedule", {}, f.published_version_id, str(sc.next_run_at))
                db.commit()
            except Exception:
                db.rollback()
                if item.cursor:
                    edit(
                        db,
                        schedules,
                        item.id,
                        last_error="Check Gmail access. Republish to reset an expired mailbox history cursor.",
                        next_run_at=now() + timedelta(minutes=1),
                    )
                    db.commit()
                logger.warning("Schedule blocked %s", item.id)
        for r in rows(
            db, runs, runs.c.status == "queued", runs.c.created_at < now() - timedelta(seconds=60)
        ):
            dispatch(r.id)
        for r in rows(
            db,
            runs,
            runs.c.status == "running",
            runs.c.started_at < now() - timedelta(seconds=duration + 30),
        ):
            finish(
                db, run_state(db, r.id), "failed", "Worker timeout. Check delivery before retrying."
            )
        cutoff = now() - timedelta(days=int(env("RETENTION_DAYS", "30")))
        stale = s.select(runs.c.id).where(runs.c.finished_at < cutoff)
        db.execute(
            steps.update()
            .where(steps.c.execution_id.in_(stale), steps.c.input_data.is_not(None))
            .values(input_data=s.null(), output_data=s.null())
        )
        db.execute(
            runs.update()
            .where(runs.c.finished_at < cutoff, runs.c.input_data.is_not(None))
            .values(input_data=s.null(), output_data=s.null())
        )
        db.commit()
