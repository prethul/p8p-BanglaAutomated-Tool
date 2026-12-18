import json
import operator
import re
from datetime import datetime, timedelta
from graphlib import CycleError, TopologicalSorter
from zoneinfo import ZoneInfo

from croniter import croniter
from pydantic import BaseModel, ConfigDict, Field

from .db import env, now, utc
from .form_schema import DEFAULT as FORM
from .form_schema import elements
from .security import safe

registry = {
    "form_trigger": FORM,
    "gmail_trigger": {"credentialId": "", "sender": "", "subjectContains": ""},
    "create_task": {
        "title": '{{input.task ?? "New task"}}',
        "details": '{{input.details ?? ""}}',
        "priority": '{{input.priority ?? "Normal"}}',
    },
    "manual_trigger": {"input": {}, "test": {}},
    "schedule_trigger": {"cron": "0 9 * * *", "timezone": "Asia/Dhaka", "start": "", "end": ""},
    "webhook_trigger": {"method": "POST", "credentialId": ""},
    "http_request": {
        "url": "",
        "method": "GET",
        "headers": {},
        "query": {},
        "body": {},
        "credentialId": "",
        "timeout": 15,
        "allowErrors": False,
    },
    "if_else": {
        "logic": "AND",
        "conditions": [{"left": "{{input.amount}}", "op": "gt", "right": 5000}],
    },
    "ai_agent": {
        "credentialId": "",
        "model": env("OPENAI_MODEL") or "gpt-4.1-mini",
        "system": "Help the user process their data.",
        "prompt": "Summarize {{input}}",
        "maxTokens": 500,
        "temperature": "",
        "memory": False,
        "provider": "openai",
        "schema": {},
        "clock": False,
    },
    "telegram": {"credentialId": "", "chatId": "", "message": "{{input}}", "parseMode": ""},
    "google_sheets": {
        "credentialId": "",
        "spreadsheetId": "",
        "sheetName": "Sheet1",
        "range": "A:Z",
        "operation": "read_rows",
        "values": ["{{input}}"],
        "search": "",
    },
}
providers = {
    "gmail_trigger": ["gmail"],
    "telegram": ["telegram"],
    "google_sheets": ["google"],
    "ai_agent": ["openai"],
    "http_request": ["bearer", "basic", "api_key"],
    "webhook_trigger": ["webhook"],
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Position(Strict):
    x: float
    y: float


class Data(Strict):
    label: str = Field(min_length=1, max_length=120)
    config: dict


class Node(Strict):
    id: str = Field(pattern="^[a-zA-Z0-9_-]{1,64}$")
    type: str
    position: Position
    data: Data


class Edge(Strict):
    id: str
    source: str
    target: str
    sourceHandle: str | None = None


class Graph(Strict):
    schemaVersion: int = 1
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    nodes: list[Node] = Field(max_length=100)
    edges: list[Edge] = Field(max_length=100)
    viewport: dict[str, float] = {}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def date(text, tz):
    d = datetime.fromisoformat(text)
    return utc(d if d.tzinfo else d.replace(tzinfo=tz))


def following(c, after=None):
    tz = ZoneInfo(c["timezone"])
    check(
        len(c["cron"].split()) == 5 and croniter.is_valid(c["cron"]), "Use a valid five-field cron"
    )
    start = after or now()
    if c.get("start"):
        start = max(start, date(c["start"], tz) - timedelta(seconds=1))
    nxt = utc(croniter(c["cron"], start.astimezone(tz)).get_next(datetime))
    return None if c.get("end") and nxt > date(c["end"], tz) else nxt


ops = {
    "eq": operator.eq,
    "ne": operator.ne,
    "gt": operator.gt,
    "lt": operator.lt,
    "gte": operator.ge,
    "lte": operator.le,
    "contains": operator.contains,
    "excludes": lambda a, b: b not in a,
    "starts": lambda a, b: a.startswith(b),
    "ends": lambda a, b: a.endswith(b),
    "empty": lambda a, b: a in ("", None, [], {}),
    "present": lambda a, b: a not in ("", None, [], {}),
    "true": lambda a, b: a is True,
    "false": lambda a, b: a is False,
}


def branch(c):
    results = []
    for item in c["conditions"]:
        a, b, op = item["left"], item.get("right"), item["op"]
        if op in ["gt", "lt", "gte", "lte", "eq", "ne"]:
            check(
                type(a) is type(b) or {type(a), type(b)} <= {int, float},
                "Condition values have incompatible types",
            )
        try:
            results.append(ops[op](a, b))
        except (KeyError, TypeError, AttributeError):
            raise ValueError("Invalid condition or incompatible data")
    return (all if c["logic"] == "AND" else any)(results)


def validate(g, strict=True):
    for node in g.nodes:
        if node.type == "formTrigger":
            node.type = "form_trigger"
    safe(g.model_dump())
    nodes = {n.id: n for n in g.nodes}
    check(
        g.schemaVersion == 1
        and len(nodes) == len(g.nodes)
        and len(nodes) <= int(env("MAX_NODE_EXECUTIONS", "100")),
        "Invalid graph version, size or duplicate ID",
    )
    check(len({e.id for e in g.edges}) == len(g.edges), "Duplicate connection ID")
    parent = {}
    sort = TopologicalSorter()
    for n in g.nodes:
        sort.add(n.id)
        check(n.type in registry, "Unsupported node")
        defaults = registry[n.type]
        raw = n.data.config
        check(set(raw) <= set(defaults) | {"retries"}, "Unsupported parameter")
        c = defaults | raw
        for k, v in defaults.items():
            if c[k] is None and v == "":
                c[k] = ""
            check(type(c[k]) is type(v), f"{n.data.label} • Invalid {k}")
        n.data.config = c
        if n.type == "form_trigger":
            for field in c["fields"]:
                if (
                    isinstance(field, dict)
                    and field.get("type") == "password"
                    and field.get("default")
                ):
                    raise ValueError("Password defaults cannot be saved")
        if not strict:
            continue
        check(
            type(c.get("retries", 0)) is int and 0 <= c.get("retries", 0) <= 3,
            "Retries must be 0–3",
        )
        for k in {
            "gmail_trigger": ["credentialId"],
            "form_trigger": ["title"],
            "create_task": ["title"],
            "http_request": ["url"],
            "telegram": ["credentialId", "chatId", "message"],
            "google_sheets": ["credentialId", "spreadsheetId", "sheetName", "range"],
            "ai_agent": ["prompt", "model"],
        }.get(n.type, []):
            check(c[k].strip(), f"{n.data.label} requires {k}")
        if n.type == "form_trigger":
            elements(c)
            check(
                len(c["title"]) <= 100 and len(c["description"]) <= 500,
                "Shorten the form title or description",
            )
        if n.type == "schedule_trigger":
            following(c)
        if n.type == "webhook_trigger":
            check(c["method"] in ["GET", "POST"], "Invalid webhook method")
        if n.type == "http_request":
            check(
                not c.get("credentialId")
                or c["url"].startswith("https://")
                and "{{" not in c["url"].split("/", 3)[2],
                "Use a fixed HTTPS origin with credentials",
            )
            check(
                c["method"] in ["GET", "POST", "PUT", "PATCH", "DELETE"]
                and c["url"].startswith(("http://", "https://"))
                and 1 <= c["timeout"] <= 30,
                "Check HTTP URL, method and timeout",
            )
        if n.type == "google_sheets":
            check(
                c["operation"] in ["read_rows", "append_row", "update_row", "search_rows"],
                "Invalid Sheets operation",
            )
        if n.type == "ai_agent":
            check(
                c["provider"] == "openai"
                and (not c["temperature"] or 0 <= float(c["temperature"]) <= 2)
                and 1 <= c["maxTokens"] <= 4096
                and "{{" not in c["system"],
                "Check provider, temperature, token limit and static system instructions",
            )
        if n.type == "if_else":
            check(
                c["logic"] in ["AND", "OR"]
                and c["conditions"]
                and all(
                    isinstance(i, dict) and i.get("op") in ops and "left" in i
                    for i in c["conditions"]
                ),
                "Invalid conditions",
            )
    for e in g.edges:
        check(
            e.source in nodes
            and e.target in nodes
            and e.target not in parent
            and not nodes[e.target].type.endswith("_trigger"),
            "Invalid connection or multiple inputs",
        )
        check(
            e.sourceHandle in (["true", "false"] if nodes[e.source].type == "if_else" else [None]),
            "Invalid branch port",
        )
        parent[e.target] = e
        sort.add(e.target, e.source)
    try:
        order = list(sort.static_order())
    except CycleError:
        raise ValueError("Circular connection")
    triggers = sum(n.type.endswith("_trigger") for n in g.nodes)
    check(
        triggers <= 1 and (not strict or triggers == 1 and len(parent) == len(nodes) - 1),
        "Connect all nodes to exactly one trigger",
    )
    return [nodes[i] for i in order], parent


pattern = re.compile(r"{{([^{}]+)}}")


def resolve(v, ctx):
    if isinstance(v, list):
        return [resolve(x, ctx) for x in v]
    if isinstance(v, dict):
        return {k: resolve(x, ctx) for k, x in v.items()}
    if not isinstance(v, str):
        return v

    def read(m):
        path, _, fallback = m[1].strip().partition("??")
        cur = ctx
        try:
            for k in re.sub(r"\[(\d+)\]", r".\1", path.strip()).split("."):
                if isinstance(cur, list) and k.isdigit():
                    cur = cur[int(k)]
                elif isinstance(cur, dict):
                    cur = cur[k]
                else:
                    raise KeyError
            return cur
        except (KeyError, IndexError):
            if fallback:
                return json.loads(fallback)
            raise ValueError("Missing upstream variable: " + path[:100])

    m = pattern.fullmatch(v)
    if m:
        return read(m)

    def sub(m):
        x = read(m)
        return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)

    return pattern.sub(sub, v)
