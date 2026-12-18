import json
import re
import secrets
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .db import (
    Session,
    add,
    audit,
    bind_workspace,
    edit,
    env,
    members,
    new,
    now,
    one,
    prod,
    s,
    spaces,
    users,
)

api = APIRouter(prefix="/api/v1")
supabase = env("SUPABASE_URL", "").rstrip("/")
if prod and not (
    supabase.startswith("https://") and env("CREDENTIAL_ENCRYPTION_KEY") and env("REDIS_URL")
):
    raise RuntimeError("Set Supabase, Redis and encryption key before launch")
if supabase:
    jwks = jwt.PyJWKClient(env("SUPABASE_JWKS_URL") or supabase + "/auth/v1/.well-known/jwks.json")


def localkey():
    p = Path("development.key")
    if not p.exists():
        try:
            with p.open("xb") as f:
                f.write(Fernet.generate_key())
        except FileExistsError:
            pass
    return p.read_bytes()


key = env("CREDENTIAL_ENCRYPTION_KEY") or localkey()
box = Fernet(key)


def seal(v):
    return box.encrypt(v.encode()).decode()


def unseal(v):
    return box.decrypt(v.encode()).decode()


sensitive = re.compile(
    "password|secret|token|authorization|api.?key|cookie|signature|private.?key", re.IGNORECASE
)


def clean(v, hidden=()):
    if isinstance(v, dict):
        return {
            k: "[redacted]" if k != "maxTokens" and sensitive.search(k) else clean(x, hidden)
            for k, x in v.items()
        }
    if isinstance(v, list):
        return [clean(x, hidden) for x in v]
    if isinstance(v, str):
        for x in hidden:
            if x:
                v = v.replace(x, "[redacted]")
        return re.sub(
            r"(?i)(?:sk-[a-z0-9_-]{12,}|bearer +[\w.-]+|\d{6,}:[\w-]{25,}|[?&](?:key|token|secret|api_key)=[^& ]+)",
            "[redacted]",
            v,
        )
    return v


def safe(v):
    if clean(v) != v:
        raise ValueError("Use the credential vault for sensitive values")
    if len(json.dumps(v, allow_nan=False)) > 250000:
        raise ValueError("Definition exceeds 250 KB")
    return v


def require(ok, msg="Resource unavailable", code=404):
    if not ok:
        raise HTTPException(code, msg)
    return ok


def session():
    with Session() as db:
        yield db
        db.commit()


DB = Depends(session, scope="function")


def make_space(db, user, name):
    w = add(db, spaces, name=name, owner_id=user)
    add(db, members, user_id=user, workspace_id=w.id, role="owner")
    return w


def signup(db, email, sub, pw=None):
    u = add(db, users, email=email, auth_user_id=sub, password=pw, timezone="Asia/Dhaka")
    make_space(db, u.id, "Personal workspace")
    return u


class Login(BaseModel):
    email: str = Field(pattern=r"^[^@ ]+@[^@ ]+\.[^@ ]+$", max_length=240)
    password: str = Field(min_length=8, max_length=256)


hasher = PasswordHasher()


@api.get("/config")
def config():
    return {
        "url": supabase,
        "key": env("SUPABASE_PUBLISHABLE_KEY", ""),
        "ai": bool(env("OPENAI_API_KEY")),
        "google": bool(env("GOOGLE_CLIENT_ID")),
    }


@api.post("/local/{action}")
def login(action: str, data: Login, db=DB):
    require(not prod and not supabase and action in ["register", "login"])
    email = data.email.lower()
    u = one(db, users, users.c.email == email)
    if action == "register":
        require(not u, "Email already registered", 409)
        u = signup(db, email, new(), hasher.hash(data.password))
    else:
        require(u and u.password, "Incorrect email or password", 401)
        try:
            hasher.verify(u.password, data.password)
        except VerifyMismatchError:
            raise HTTPException(401, "Incorrect email or password")
    return {
        "access_token": jwt.encode(
            {
                "sub": u.auth_user_id,
                "exp": now() + timedelta(hours=12),
                "jti": secrets.token_hex(16),
            },
            key,
            algorithm="HS256",
        )
    }


def identity(db, token):
    try:
        if supabase:
            data = jwt.decode(
                token,
                jwks.get_signing_key_from_jwt(token).key,
                algorithms=["ES256", "RS256"],
                issuer=supabase + "/auth/v1",
                audience="authenticated",
                options={"require": ["exp", "sub", "email"]},
            )
            require(data.get("role") == "authenticated" and data["email"], "Sign in required", 401)
        else:
            data = jwt.decode(token, key, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired")
    u = one(db, users, users.c.auth_user_id == data["sub"])
    if not u and supabase:
        u = signup(db, data["email"], data["sub"])
        db.commit()
    return require(u, "Sign in required", 401)


def actor(db=DB, authorization: str = Header("")):
    return identity(db, authorization.removeprefix("Bearer "))


User = Depends(actor)


def scope(request: Request, db=DB, u=User, x_workspace: str = Header("")):
    m = require(one(db, members, members.c.workspace_id == x_workspace, members.c.user_id == u.id))
    bind_workspace(db, m.workspace_id)
    if request.method != "GET":
        require(m.role != "viewer", "Read-only workspace", 403)
        add(
            db,
            audit,
            workspace_id=m.workspace_id,
            user_id=u.id,
            action=request.method,
            resource_type=request.scope["route"].path,
        )
    return m


Workspace = Depends(scope)


def profile(u):
    return {k: u[k] for k in ["id", "email", "full_name", "timezone", "avatar_url", "goal"]}


@api.get("/auth/me")
def me(u=User):
    return profile(u)


@api.patch("/auth/me")
def update_user(data: dict, u=User, db=DB):
    if data.get("timezone"):
        ZoneInfo(data["timezone"])
    return profile(
        edit(
            db,
            users,
            u.id,
            **{k: str(v)[:120] for k, v in data.items() if k in ["full_name", "timezone", "goal"]},
        )
    )


@api.get("/workspaces")
def list_spaces(u=User, db=DB):
    return (
        db.execute(
            s.select(spaces, members.c.role)
            .join(members)
            .where(members.c.user_id == u.id)
            .order_by(spaces.c.created_at)
        )
        .mappings()
        .all()
    )


class Name(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@api.post("/workspaces")
def create_space(data: Name, u=User, db=DB):
    return make_space(db, u.id, data.name)


@api.get("/workspaces/{id}")
def space(id: str, w=Workspace, db=DB):
    require(id == w.workspace_id)
    return one(db, spaces, spaces.c.id == id)


@api.patch("/workspaces/{id}")
def rename(id: str, data: Name, w=Workspace, db=DB):
    require(id == w.workspace_id and w.role in ["admin", "owner"])
    return edit(db, spaces, id, name=data.name)


@api.post("/workspaces/{id}/members")
def invite(id: str, data: dict, w=Workspace, db=DB):
    require(
        id == w.workspace_id
        and w.role == "owner"
        and data.get("role") in ["admin", "viewer", "editor"]
    )
    u = require(one(db, users, users.c.email == data.get("email")), "Account must already exist")
    return add(db, members, user_id=u.id, workspace_id=id, role=data["role"])
