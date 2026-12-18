import time
import uuid

import pytest
from fastapi.testclient import TestClient

from app import integrations
from app.ai import Part, Plan, build
from app.db import Session, edit, engine, meta, now, one, schedules
from app.engine import execute, scan
from app.graph import Graph, branch, registry, resolve, validate
from app.integrations import DeliveryError, public, request_public, sheets, telegram
from app.main import app
from app.security import clean, seal, unseal
from app.templates import catalog

meta.create_all(engine)


@pytest.fixture
def client():
    with TestClient(app, base_url="http://testserver/api/v1/") as c:
        assert c.get("auth/me").status_code == 401
        login = c.post(
            "local/register",
            json={"email": f"{uuid.uuid4()}@example.org", "password": "testing123"},
        )
        c.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        c.headers["X-Workspace"] = c.get("workspaces").json()[0]["id"]
        yield c


def graph(*types):
    return {
        "name": "Pipeline",
        "nodes": [
            {
                "id": str(i),
                "type": t,
                "position": {"x": i * 300, "y": 1},
                "data": {"label": t, "config": {}},
            }
            for i, t in enumerate(types)
        ],
        "edges": [
            {"source": str(i), "target": str(i + 1), "id": str(i)} for i in range(len(types) - 1)
        ],
    }


def create(c, g):
    r = c.post("workflows", json=g)
    assert r.is_success, r.text
    return "workflows/" + r.json()["id"]


def wait(c, id):
    for _ in range(120):
        r = c.get("executions/" + id).json()
        if r["status"] not in ["queued", "running"]:
            return r
        time.sleep(0.05)
    pytest.fail("execution timed out")


def test_manual(client):
    c = client
    p = create(c, graph("manual_trigger"))
    assert c.get(p + "/export").json()["schemaVersion"] == 1
    r = wait(c, c.post(p + "/execute", json={"input": {"a": 1}}).json()["id"])
    assert r["status"] == "succeeded" and r["output_data"]["0"]["a"] == 1
    execute.run(r["id"])
    assert len(c.get("executions/" + r["id"] + "/steps").json()) == 1
    assert c.get("analytics/overview").json()["Executions"] == 1
    assert c.post(p + "/duplicate").is_success
    assert len(c.get("templates").json()) == 10
    assert c.get("settings").status_code == 404
    c.headers["X-Workspace"] = c.post("workspaces", json={"name": "Other"}).json()["id"]
    assert c.get(p).status_code == 404
    assert c.get("executions/" + r["id"]).status_code == 404
    assert c.get("analytics/overview").json()["Executions"] == 0


def test_hook(client):
    c = client
    g = graph("webhook_trigger")
    key = c.post(
        "credentials", json={"name": "test", "provider": "webhook", "secret": "private"}
    ).json()
    assert "private" not in str(c.get("credentials").json())
    g["nodes"][0]["data"]["config"]["credentialId"] = key["id"]
    p = create(c, g)
    assert c.post(p + "/activate").is_success
    url = "webhooks/" + c.get(p).json()["links"]["live"].split("/")[-1]
    assert c.post(url, json={}).status_code == 401
    h = {"X-Webhook-Secret": "private", "Idempotency-Key": "1"}
    a = c.post(url, json={"amount": 1}, headers=h).json()
    assert c.post(url, json={}, headers=h).json() == a
    r = wait(c, a["id"])
    assert "private" not in str(r) and r["input_data"]["body"]["amount"] == 1
    c.post(p + "/deactivate")
    assert c.post(url, json={}, headers=h).status_code == 404


def test_schedule(client):
    p = create(client, graph("schedule_trigger"))
    assert client.post(p + "/activate").is_success
    with Session.begin() as db:
        sc = one(db, schedules, schedules.c.workflow_id == p.split("/")[-1])
        edit(db, schedules, sc.id, next_run_at=now())
    scan.run()
    scan.run()
    jobs = client.get("executions").json()
    assert len(jobs) == 1
    assert wait(client, jobs[0]["id"])["status"] == "succeeded"


def test_conditional(client, monkeypatch):
    calls = []

    def fetch(c, *args):
        calls.append(c)
        if len(calls) == 1:
            raise DeliveryError("Transient")
        return {"status": 200}

    monkeypatch.setattr("app.engine.request_public", fetch)
    g = catalog[1]["definition_json"].copy()
    g["nodes"][2]["data"]["config"]["retries"] = 1
    p = create(client, g)
    r = wait(client, client.post(p + "/execute").json()["id"])
    assert r["status"] == "succeeded" and len(calls) == 2
    assert sorted(x["status"] for x in r["steps"]) == [
        "skipped",
        "succeeded",
        "succeeded",
        "succeeded",
    ]


def test_validation():
    with pytest.raises(ValueError):
        validate(Graph(**graph("manual_trigger", "http_request")))
    g = graph("http_request", "http_request")
    g["edges"].append({"id": "x", "source": "1", "target": "0"})
    with pytest.raises(ValueError, match="Circular"):
        validate(Graph(**g), False)
    assert resolve("{{input.a[0]}}", {"input": {"a": [1]}}) == 1
    with pytest.raises(ValueError):
        resolve("{{env.KEY}}", {})
    assert not branch({"logic": "OR", "conditions": [{"op": "false", "left": True}]})


def test_security():
    for ip in ["127.0.0.1", "::1", "169.254.169.254", "10.0.0.1", "::ffff:127.0.0.1", "224.0.0.1"]:
        assert not public(ip)
    with pytest.raises(ValueError):
        request_public({"url": "http://127.0.0.1"}, "", "")
    assert unseal(seal("private")) == "private" and "private" not in seal("private")
    assert "private" not in str(clean({"authorization": "private", "sub": {"password": "private"}}))


def test_providers(monkeypatch):
    calls = []

    def fake(method, url, **kw):
        calls.append((method, url, kw))
        return {
            "ok": True,
            "result": {"message_id": 1},
            "range": "A1",
            "values": [["a"]],
            "access_token": "mock",
        }

    monkeypatch.setattr(integrations, "call", fake)
    assert telegram("123:abc", registry["telegram"])["message_id"] == 1
    assert sheets("refresh", registry["google_sheets"] | {"spreadsheetId": "sheet"})["rows"] == [
        ["a"]
    ]
    sheets(
        "refresh", registry["google_sheets"] | {"spreadsheetId": "sheet", "operation": "append_row"}
    )
    assert calls[-1][1].endswith(":append")


def test_ai():
    part = Part(
        type="manual_trigger", label="Start", id="a", config_json="{}", parent="", branch=""
    )
    p = Plan(name="Plan", summary="Test", nodes=[part], questions=[])
    assert build(p, "test", Graph(**graph()))["nodes"][0]["id"] == "a"
    p.nodes[0].type = "unknown"
    with pytest.raises(ValueError):
        build(p, "test", Graph(**graph()))


def test_cancel(client, monkeypatch):
    monkeypatch.setattr("app.engine.dispatch", lambda _: None)
    p = create(client, graph("manual_trigger"))
    id = client.post(p + "/execute").json()["id"]
    assert client.post("executions/" + id + "/cancel").json()["status"] == "cancelled"
    execute.run(id)
    assert client.get("executions/" + id).json()["steps"] == []


def test_generation_correction(client, monkeypatch):
    from types import SimpleNamespace

    from app import ai

    class Planner:
        def with_structured_output(self, *args, **kwargs):
            return self

        def invoke(self, messages):
            kind = "manual_trigger" if len(messages) > 2 else "unknown"
            part = Part(id="a", type=kind, label="Start", config_json="{}", parent="", branch="")
            return {
                "parsed": Plan(name="Draft", summary="Manual", questions=[], nodes=[part]),
                "raw": SimpleNamespace(usage_metadata={"total_tokens": 3}),
            }

    monkeypatch.setattr(ai, "model", lambda *args: Planner())
    res = client.post("ai/generate-workflow", json={"prompt": "Start manually"})
    assert res.json()["graph"]["nodes"][0]["type"] == "manual_trigger"
    assert client.get("analytics/usage").json()["tokens"] == 6
    assert client.get("workflows").json() == []


def test_published_version_and_history(client):
    p = create(client, graph("webhook_trigger"))
    assert client.post(p + "/activate").is_success
    f = client.get(p).json()
    assert client.patch(p, json=graph("manual_trigger")).is_success
    h = client.post("webhooks/" + f["links"]["live"].split("/")[-1], json={}).json()
    assert wait(client, h["id"])["workflow_version_id"] == f["published_version_id"]
    assert client.post(p + "/restore/" + f["current_version_id"]).is_success
    assert len(client.get(p + "/versions").json()) == 3


def test_simultaneous_branches(client):
    g = graph("manual_trigger", "if_else", "if_else")
    g["edges"][1]["source"] = "0"
    g["nodes"][0]["data"]["config"]["input"] = {"amount": 7000}
    p = create(client, g)
    r = wait(client, client.post(p + "/execute").json()["id"])
    assert r["status"] == "succeeded" and len(r["steps"]) == 3
    events = client.get("executions/" + r["id"] + "/events").json()
    assert [x["sequence_number"] for x in events] == list(range(1, len(events) + 1))


def test_rbac(client):
    p = create(client, graph("manual_trigger"))
    email = f"{uuid.uuid4()}@example.org"
    t = client.post("local/register", json={"email": email, "password": "testing123"}).json()
    original = client.headers["Authorization"]
    client.headers["Authorization"] = "Bearer " + t["access_token"]
    assert client.get(p).status_code == 404
    client.headers["Authorization"] = original
    assert client.post(
        "workspaces/" + client.headers["X-Workspace"] + "/members",
        json={"email": email, "role": "viewer"},
    ).is_success
    client.headers["Authorization"] = "Bearer " + t["access_token"]
    assert client.get(p).is_success
    assert client.post(p + "/execute").status_code == 403


def test_socket_replay(client):
    p = create(client, graph("manual_trigger"))
    r = wait(client, client.post(p + "/execute").json()["id"])
    with client.websocket_connect("ws://testserver/ws/executions/" + r["id"]) as ws:
        ws.send_json({"token": client.headers["Authorization"].split()[1], "after": 1})
        assert ws.receive_json()["type"] == "execution.started"
        assert ws.receive_json()["type"] == "node.started"
        assert ws.receive_json()["type"] == "node.completed"
        assert ws.receive_json()["type"] == "execution.completed"


def test_memory_boundary(client, monkeypatch):
    from app import ai

    observed = []
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")

    def fake(secret, c):
        observed.append(c.get("_history", []))
        return {"text": "sample", "usageCount": 1}

    monkeypatch.setattr(ai, "agent", fake)
    g = graph("manual_trigger", "ai_agent")
    g["nodes"][1]["data"]["config"]["memory"] = True
    p = create(client, g)
    for sample in [False, False, True]:
        r = wait(client, client.post(p + "/execute", json={"test": sample}).json()["id"])
        assert r["status"] == "succeeded"
    assert [len(h) for h in observed] == [0, 1, 0]


def test_custom_form(client):
    g = graph("form_trigger", "create_task")
    g["nodes"][0]["data"]["config"] = {
        "responseMode": "finished",
        "fields": [
            {"key": "task", "label": "Task", "required": True},
            {"key": "pin", "label": "PIN", "type": "password"},
        ],
    }
    p = create(client, g)
    for action, mode in [("listen", "form-test"), ("activate", "form")]:
        res = client.post(p + "/" + action)
        assert res.is_success, res.text
        url = "forms/" + client.get(p).json()["links"][mode].split("/")[-1]
        payload = {
            "values": {"task": "Call customer", "pin": "909090"},
            "submissionId": str(uuid.uuid4()),
        }
        assert client.get(url).json()["mode"] == mode
        assert client.post(url, json=payload | {"values": {}}).status_code == 422
        assert client.post(url, json=payload).status_code == 202
        assert client.post(url, json=payload).status_code == 202
        assert len(client.get("tasks").json()) == (1 if mode == "form-test" else 2)
        run = client.get("executions").json()[0]
        assert "909090" not in client.get("executions/" + run["id"]).text
        assert client.post(
            p + ("/stop-listening" if mode == "form-test" else "/deactivate")
        ).is_success
        assert client.post(url, json=payload).status_code == 404


def test_gmail_incremental_delivery(client, monkeypatch):
    from types import SimpleNamespace

    from app import gmail
    from app.integrations import store

    w = SimpleNamespace(
        workspace_id=client.headers["X-Workspace"], user_id=client.get("auth/me").json()["id"]
    )
    with Session.begin() as db:
        cred = store(db, w, "Test mailbox", "gmail", "fixture")
    monkeypatch.setattr(gmail, "baseline", lambda secret: "100")
    monkeypatch.setattr(gmail, "headers", lambda secret: {})

    def provider(method, url, **kwargs):
        if url.endswith("/history"):
            return {
                "historyId": "102",
                "history": [{"id": "101", "messagesAdded": [{"message": {"id": "abc"}}]}],
            }
        return {
            "labelIds": ["INBOX"],
            "payload": {
                "headers": [
                    {"name": "Subject", "value": "Meeting"},
                    {"name": "From", "value": "alice@example.org"},
                ]
            },
        }

    monkeypatch.setattr(gmail, "call", provider)
    g = graph("gmail_trigger", "create_task")
    g["nodes"][0]["data"]["config"] = {"credentialId": cred["id"]}
    g["nodes"][1]["data"]["config"] = {"title": "{{input.subject}}"}
    p = create(client, g)
    assert client.post(p + "/activate").is_success
    for _ in range(2):
        with Session.begin() as db:
            sc = one(db, schedules, schedules.c.workflow_id == p.split("/")[-1])
            edit(db, schedules, sc.id, next_run_at=now())
        scan.run()
    jobs = client.get("executions").json()
    assert len(jobs) == 1 and wait(client, jobs[0]["id"])["status"] == "succeeded"
    assert client.get("tasks").json()[0]["title"] == "Meeting"
