import os,tempfile,time,uuid
from pathlib import Path
tmp=Path(".cache")
tmp.mkdir(exist_ok=True)
os.environ.update(APP_ENV="development",SUPABASE_URL="",REDIS_URL="",DATABASE_URL="sqlite:///"+str(tmp/f"{uuid.uuid4()}.db"),OPENAI_API_KEY="")
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import meta,engine,Session,now,schedules,edit,one,runs,steps,rows
from app.graph import validate,Graph,resolve,registry,branch
from app.engine import execute,scan
from app.integrations import public,request_public,telegram,sheets,DeliveryError
from app.security import seal,unseal,clean
from app.templates import catalog
from app.ai import build,Plan,Part
from app import integrations
meta.create_all(engine)
@pytest.fixture
def client():
 with TestClient(app,base_url="http://testserver/api/v1/") as c:
    assert c.get("auth/me").status_code==401
    login=c.post("local/register",json={"email":f"{uuid.uuid4()}@example.org","password":"testing123"})
    c.headers["Authorization"]="Bearer "+login.json()["access_token"]
    c.headers["X-Workspace"]=c.get("workspaces").json()[0]["id"]
    yield c
def graph(*types):
 return {"name":"Pipeline","nodes":[{"id":str(i),"type":t,"position":{"x":i*300,"y":1},"data":{"label":t,"config":{}}} for i,t in enumerate(types)],"edges":[{"source":str(i),"target":str(i+1),"id":str(i)} for i in range(len(types)-1)]}
def create(c,g):
 r=c.post("workflows",json=g)
 assert r.is_success,r.text
 return "workflows/"+r.json()["id"]
def wait(c,id):
 for _ in range(120):
    r=c.get("executions/"+id).json()
    if r["status"] not in ["queued","running"]:return r
    time.sleep(.05)
 pytest.fail("execution timed out")
def test_manual(client):
 c=client
 p=create(c,graph("manual_trigger"))
 assert c.get(p+"/export").json()["schemaVersion"]==1
 r=wait(c,c.post(p+"/execute",json={"input":{"a":1}}).json()["id"])
 assert r["status"]=="succeeded" and r["output_data"]["0"]["a"]==1
 execute.run(r["id"])
 assert len(c.get("executions/"+r["id"]+"/steps").json())==1
 assert c.get("analytics/overview").json()["Executions"]==1
 assert c.post(p+"/duplicate").is_success
 assert len(c.get("templates").json())==8
 assert c.get("settings").status_code==404
 c.headers["X-Workspace"]=c.post("workspaces",json={"name":"Other"}).json()["id"]
 assert c.get(p).status_code==404
 assert c.get("executions/"+r["id"]).status_code==404
 assert c.get("analytics/overview").json()["Executions"]==0
def test_hook(client):
 c=client
 g=graph("webhook_trigger")
 key=c.post("credentials",json={"name":"test","provider":"webhook","secret":"private"}).json()
 assert "private" not in str(c.get("credentials").json())
 g["nodes"][0]["data"]["config"]["credentialId"]=key["id"]
 p=create(c,g)
 assert c.post(p+"/activate").is_success
 url="webhooks/"+c.get(p).json()["links"]["live"].split("/")[-1]
 assert c.post(url,json={}).status_code==401
 h={"X-Webhook-Secret":"private","Idempotency-Key":"1"}
 a=c.post(url,json={"amount":1},headers=h).json()
 assert c.post(url,json={},headers=h).json()==a
 r=wait(c,a["id"])
 assert "private" not in str(r) and r["input_data"]["body"]["amount"]==1
 c.post(p+"/deactivate")
 assert c.post(url,json={},headers=h).status_code==404
def test_schedule(client):
 p=create(client,graph("schedule_trigger"))
 assert client.post(p+"/activate").is_success
 with Session.begin() as db:
    sc=one(db,schedules,schedules.c.workflow_id==p.split("/")[-1])
    edit(db,schedules,sc.id,next_run_at=now())
 scan.run();scan.run()
 jobs=client.get("executions").json()
 assert len(jobs)==1
 assert wait(client,jobs[0]["id"])["status"]=="succeeded"
def test_conditional(client,monkeypatch):
 calls=[]
 def fetch(c,*args):
    calls.append(c)
    if len(calls)==1:raise DeliveryError("Transient")
    return {"status":200}
 monkeypatch.setattr("app.engine.request_public",fetch)
 g=catalog[1]["definition_json"].copy()
 g["nodes"][2]["data"]["config"]["retries"]=1
 p=create(client,g)
 r=wait(client,client.post(p+"/execute").json()["id"])
 assert r["status"]=="succeeded" and len(calls)==2
 assert sorted(x["status"] for x in r["steps"])==["skipped","succeeded","succeeded","succeeded"]
def test_validation():
 with pytest.raises(ValueError):validate(Graph(**graph("manual_trigger","http_request")))
 g=graph("http_request","http_request")
 g["edges"].append({"id":"x","source":"1","target":"0"})
 with pytest.raises(ValueError,match="Circular"):validate(Graph(**g),False)
 assert resolve("{{input.a[0]}}",{"input":{"a":[1]}})==1
 with pytest.raises(ValueError):resolve("{{env.KEY}}",{})
 assert not branch({"logic":"OR","conditions":[{"op":"false","left":True}]})
def test_security():
 for ip in ["127.0.0.1","::1","169.254.169.254","10.0.0.1","::ffff:127.0.0.1","224.0.0.1"]:assert not public(ip)
 with pytest.raises(ValueError):request_public({"url":"http://127.0.0.1"},"","")
 assert unseal(seal("private"))=="private" and "private" not in seal("private")
 assert "private" not in str(clean({"authorization":"private","sub":{"password":"private"}}))
def test_providers(monkeypatch):
 calls=[]
 def fake(method,url,**kw):
    calls.append((method,url,kw))
    return {"ok":True,"result":{"message_id":1},"range":"A1","values":[["a"]],"access_token":"mock"}
 monkeypatch.setattr(integrations,"call",fake)
 assert telegram("123:abc",registry["telegram"])["message_id"]==1
 assert sheets("refresh",registry["google_sheets"]|{"spreadsheetId":"sheet"})["rows"]==[["a"]]
 sheets("refresh",registry["google_sheets"]|{"spreadsheetId":"sheet","operation":"append_row"})
 assert calls[-1][1].endswith(":append")
def test_ai():
 part=Part(type="manual_trigger",label="Start",id="a",config_json="{}",parent="",branch="")
 p=Plan(name="Plan",summary="Test",nodes=[part],questions=[])
 assert build(p,"test",Graph(**graph()))["nodes"][0]["id"]=="a"
 p.nodes[0].type="unknown"
 with pytest.raises(ValueError):build(p,"test",Graph(**graph()))
def test_cancel(client,monkeypatch):
 monkeypatch.setattr("app.engine.dispatch",lambda _:None)
 p=create(client,graph("manual_trigger"))
 id=client.post(p+"/execute").json()["id"]
 assert client.post("executions/"+id+"/cancel").json()["status"]=="cancelled"
 execute.run(id)
 assert client.get("executions/"+id).json()["steps"]==[]
