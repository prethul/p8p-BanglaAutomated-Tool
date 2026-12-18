from .db import Session, add, one, rows, templates
from .graph import Graph, registry, validate
from .security import DB, Workspace, api, require
from .workflows import save

manual,schedule,web="manual_trigger","schedule_trigger","webhook_trigger"
http,condition,agent,telegram,sheets="http_request","if_else","ai_agent","telegram","google_sheets"


def template(name, desc, category, *parts):
    nodes = []
    edges = []
    for i, part in enumerate(parts):
        kind, c, parent, port = (part if isinstance(part, tuple) else (part,)) + ({}, i, None)[
            (len(part) - 1 if isinstance(part, tuple) else 0) :
        ]
        nodes.append(
            {
                "id": f"n{i + 1}",
                "type": kind,
                "position": {"x": 100 + parent * 330, "y": 100 + (160 if port == "false" else 0)},
                "data": {"label": kind.replace("_", " ").title(), "config": registry[kind] | c},
            }
        )
        if i:
            edges.append(
                {"id": f"e{i}", "source": f"n{parent}", "target": f"n{i + 1}", "sourceHandle": port}
            )
    g = Graph(name=name, description=desc, nodes=nodes, edges=edges)
    validate(g, False)
    return {
        "name": name,
        "category": category,
        "description": desc,
        "definition_json": g.model_dump(),
        "is_public": True,
    }


url = "https://jsonplaceholder.typicode.com/todos/"
catalog = [
    template(
        "Simple Manual API Request",
        "Fetch one task from a public JSON API.",
        "API",
        manual,
        (http, {"url": url + "1"}),
    ),
    template(
        "Conditional Data Processing",
        "Choose a task based on the amount. Edit the trigger input to switch branches.",
        "Logic",
        (manual, {"input": {"amount": 5500}}),
        condition,
        (http, {"url": url + "1"}, 2, "true"),
        (http, {"url": url + "2"}, 2, "false"),
    ),
    template(
        "Daily Sales Summary",
        "Read a sales sheet at 9 AM and send a summary.",
        "Reports",
        schedule,
        sheets,
        (agent, {"prompt": "Summarize sales {{input.rows}}"}),
        (telegram, {"message": "{{input.text}}"}),
    ),
    template(
        "Webhook Lead Collection",
        "Append incoming name and email to a sheet and notify the team.",
        "Sales",
        web,
        (
            sheets,
            {"operation": "append_row", "values": ["{{input.body.name}}", "{{input.body.email}}"]},
        ),
        (telegram, {"message": "New lead: {{trigger.body.name}}"}),
    ),
    template(
        "AI Text Summarizer",
        "Paste text into the trigger to create a short summary.",
        "AI",
        (manual, {"input": {"text": "Replace this with a document."}}),
        (agent, {"prompt": "Summarize {{input.text}}"}),
    ),
    template(
        "Website Status Notification",
        "Check a URL hourly. Send an alert for HTTP errors.",
        "Monitoring",
        (schedule, {"cron": "0 * * * *"}),
        (http, {"url": "https://example.com", "allowErrors": True}),
        (condition, {"conditions": [{"left": "{{input.status}}", "op": "gte", "right": 400}]}),
        (telegram, {"message": "HTTP {{input.status}}"}, 3, "true"),
    ),
    template(
        "AI Customer Inquiry Classifier",
        "Classify incoming messages and forward urgent requests.",
        "Support",
        web,
        (
            agent,
            {"prompt": "Respond with urgent or normal only. Message: {{trigger.body.message}}"},
        ),
        (condition, {"conditions": [{"left": "{{input.text}}", "op": "eq", "right": "urgent"}]}),
        (telegram, {"message": "{{trigger.body.message}}"}, 3, "true"),
    ),
    template(
        "Spreadsheet Notification",
        "Read rows on demand and send them to a Telegram chat.",
        "Data",
        manual,
        sheets,
        (telegram, {"message": "{{input.rows}}"}),
    ),
    template("Task request form","Publish the form and share its link. Each submission adds a task to this workspace.","Productivity","form_trigger",("create_task",{"details":"{{input.name}} <{{input.email}}>\\n{{input.details}}"})),
    template("Gmail to tasks","Connect Gmail and publish to create a task for every matching new inbox message.","Productivity","gmail_trigger",("create_task",{"title":"{{input.subject}}","details":"From {{input.sender}} on {{input.date}}","priority":"Normal"})),
]


def seed():
    with Session.begin() as db:
        for t in catalog:
            if not one(db, templates, templates.c.name == t["name"]):
                add(db, templates, **t)


@api.get("/templates")
def listing(db=DB):
    return rows(db, templates, templates.c.is_public.is_(True))[::-1]


@api.get("/templates/{id}")
def detail(id: str, db=DB):
    return require(one(db, templates, templates.c.id == id, templates.c.is_public.is_(True)))


@api.post("/templates/{id}/use")
def use(id: str, w=Workspace, db=DB):
    return save(db, w, Graph(**detail(id, db).definition_json))
