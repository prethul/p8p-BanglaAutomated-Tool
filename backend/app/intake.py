from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, UUID4, StrictBool
from .db import hooks, flows, one, tasks, edit, rows
from .security import DB, Workspace, api, require
from .workflows import version
from .engine import enqueue

class Submission(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True,extra="forbid")
    name:str=Field(min_length=1,max_length=100)
    email:str=Field(max_length=254,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    task:str=Field(min_length=1,max_length=180)
    priority:Literal["Low","Normal","High"]="Normal"
    details:str=Field(max_length=3000,default="")
    submissionId:UUID4

def published(db,endpoint,lock=False):
    h=require(one(db,hooks,hooks.c.endpoint_identifier==endpoint,hooks.c.node_id=="form",hooks.c.is_active.is_(True)),"Form unavailable")
    f=require(one(db,flows,flows.c.id==h.workflow_id,flows.c.status=="active",flows.c.deleted_at.is_(None),flows.c.published_version_id==h.version_id,lock=lock),"Form unavailable")
    return f

@api.get("/forms/{endpoint}")
def form(endpoint:str,db=DB):
    f=published(db,endpoint)
    g=version(db,f,f.published_version_id).definition_json
    c=next(n for n in g["nodes"] if n["type"]=="form_trigger")["data"]["config"]
    return {"title":c["title"],"description":c["description"]}

@api.post("/forms/{endpoint}",status_code=202)
def submit(endpoint:str,data:Submission,db=DB):
    f=published(db,endpoint,True)
    r=enqueue(db,f,"form",data.model_dump(exclude={"submissionId"}),f.published_version_id,str(data.submissionId))
    return {"id":r.id}

@api.get("/tasks")
def list_tasks(done:bool=False,offset:int=0,w=Workspace,db=DB):
    return rows(db,tasks,tasks.c.workspace_id==w.workspace_id,tasks.c.done==done,limit=50,offset=max(0,offset))

class TaskState(BaseModel):
    done:StrictBool

@api.patch("/tasks/{id}")
def update_task(id:str,data:TaskState,w=Workspace,db=DB):
    row=require(one(db,tasks,tasks.c.workspace_id==w.workspace_id,tasks.c.id==id))
    return edit(db,tasks,row.id,done=data.done)
