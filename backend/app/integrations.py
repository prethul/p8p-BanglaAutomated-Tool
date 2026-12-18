import base64
import hashlib
import ipaddress
import json
import re
import secrets
import socket
import time
from datetime import timedelta
from urllib.parse import quote, urlencode

import httpx
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from .db import add, creds, edit, env, members, now, oauth, one, rows
from .graph import check
from .security import DB, Workspace, api, clean, require, seal, unseal


class DeliveryError(Exception):
    def __init__(self, msg, delay=0):
        super().__init__(msg)
        self.delay = delay


def public(ip):
    a = ipaddress.ip_address(ip)
    return (
        a.is_global
        and not (
            a.is_multicast
            or a.is_reserved
            or a.is_loopback
            or a.is_link_local
            or a.is_unspecified
            or getattr(a, "ipv4_mapped", None)
        )
        and str(a) != "168.63.129.16"
        and (
            a.version == 4
            or a in ipaddress.ip_network("2000::/3")
            and not a.sixtofour
            and not a.teredo
        )
    )


def request_public(c, secret, provider):
    start = time.monotonic()
    url = httpx.URL(c["url"])
    check(
        url.scheme in ["http", "https"]
        and url.host
        and not url.userinfo
        and "%" not in url.host
        and url.port in [None, 80, 443],
        "Use a public HTTP or HTTPS URL on a standard port",
    )
    try:
        addresses = [
            r[4][0] for r in socket.getaddrinfo(url.host, url.port or 443, type=socket.SOCK_STREAM)
        ]
    except OSError:
        raise DeliveryError("Cannot resolve destination")
    check(addresses and all(public(ip) for ip in addresses), "Destination is restricted")
    headers = httpx.Headers(c["headers"])
    check(
        not set(headers)
        & {
            "host",
            "content-length",
            "transfer-encoding",
            "connection",
            "upgrade",
            "proxy-authorization",
            "authorization",
            "cookie",
        },
        "Reserved header",
    )
    headers["host"] = url.netloc.decode()
    headers["accept-encoding"] = "identity"
    hidden = [secret]
    if secret:
        host, secret = json.loads(secret)
        hidden.append(secret)
        check(url.host.lower() == host, "Credential does not match destination host")
        check(url.scheme == "https" and "{{" not in c["url"], "Use HTTPS for credentials")
        if provider == "basic":
            hidden.extend([base64.b64encode(secret.encode()).decode(), secret.partition(":")[2]])
            headers["authorization"] = "Basic " + hidden[-2]
        elif provider == "bearer":
            headers["authorization"] = "Bearer " + secret
        else:
            headers["x-api-key"] = secret
    try:
        with httpx.Client(trust_env=False, timeout=c["timeout"], follow_redirects=False) as client:
            with client.stream(
                c["method"],
                url.copy_with(host=addresses[0]),
                headers=headers,
                params=c["query"] or None,
                json=c["body"] if c["method"] != "GET" else None,
                extensions={"sni_hostname": url.raw_host.decode()},
            ) as res:
                check(not res.is_redirect, "Redirect blocked. Enter the final URL.")
                if res.is_error and not c["allowErrors"]:
                    raise DeliveryError(f"Destination returned HTTP {res.status_code}")
                check(
                    res.headers.get("content-encoding", "identity") == "identity",
                    "Compressed response refused",
                )
                buf = bytearray()
                for chunk in res.iter_raw():
                    buf.extend(chunk)
                    check(
                        len(buf) <= int(env("MAX_HTTP_RESPONSE_BYTES", "1000000")),
                        "Response size limit exceeded",
                    )
                    check(time.monotonic() - start <= c["timeout"], "Request timed out")
                try:
                    body = json.loads(buf)
                except (ValueError, UnicodeError):
                    body = buf.decode(errors="replace")
                return clean(
                    {
                        "status": res.status_code,
                        "headers": dict(res.headers),
                        "body": body,
                        "durationMs": int(1000 * (time.monotonic() - start)),
                    },
                    hidden,
                )
    except httpx.HTTPError:
        raise DeliveryError("Network or TLS error. Delivery uncertain, check before retrying.")


def call(method, url, **args):
    try:
        r = httpx.request(method, url, timeout=20, follow_redirects=False, **args)
    except httpx.HTTPError:
        raise DeliveryError("Provider unavailable. Delivery uncertain, check before retrying.")
    if r.status_code == 429:
        raise DeliveryError("Provider rate limit. Wait before retrying.", 5)
    if not r.is_success:
        raise DeliveryError(
            f"Provider HTTP {r.status_code}. Check access, resource ID and parameters."
        )
    check(len(r.content) < 2000000, "Provider response too large")
    if url.endswith("/revoke"):
        return {}
    return r.json() if r.content else {}


def telegram(secret, c=None):
    check(re.fullmatch(r"[0-9]+:[\w-]+", secret), "Invalid bot token")
    base = "https://api.telegram.org/bot" + secret
    if c is None:
        return call("GET", base + "/getMe")["result"]["username"]
    payload = {"chat_id": c["chatId"], "text": c["message"]}
    if c["parseMode"]:
        payload["parse_mode"] = c["parseMode"]
    result = call("POST", base + "/sendMessage", json=payload)
    check(result.get("ok"), "Telegram rejected the message")
    return result["result"]


def google_token(**values):
    return call(
        "POST",
        "https://oauth2.googleapis.com/token",
        data=dict(
            client_id=env("GOOGLE_CLIENT_ID"), client_secret=env("GOOGLE_CLIENT_SECRET"), **values
        ),
    )


def refresh(secret):
    return google_token(grant_type="refresh_token", refresh_token=secret)["access_token"]


def sheets(secret, c):
    headers = {"Authorization": "Bearer " + refresh(secret)}
    check(re.fullmatch(r"[\w-]+", c["spreadsheetId"]), "Invalid spreadsheet ID")
    base = "https://sheets.googleapis.com/v4/spreadsheets/" + c["spreadsheetId"]
    a1 = "'" + c["sheetName"].replace("'", "''") + "'!" + c["range"]
    url = base + "/values/" + quote(a1, safe="")
    op = c["operation"]
    if op in ["read_rows", "search_rows"]:
        result = call("GET", url, headers=headers)
        data = result.get("values", [])
        if op == "search_rows":
            data = [row for row in data if c["search"].casefold() in str(row).casefold()]
        return {"range": result["range"], "rows": data}
    append = op == "append_row"
    check(append or op == "update_row", "Unsupported operation")
    return call(
        "POST" if append else "PUT",
        url + (":append" if append else ""),
        headers=headers,
        params={"valueInputOption": "RAW"},
        json={
            "values": [
                [
                    json.dumps(x, ensure_ascii=False) if isinstance(x, (dict, list)) else x
                    for x in c["values"]
                ]
            ]
        },
    )


class Secret(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    provider: str
    secret: str = Field(min_length=1, max_length=8192)
    hostname: str = ""

    def payload(self):
        if self.provider not in ["basic", "bearer", "api_key"]:
            return self.secret
        check(re.fullmatch(r"[a-zA-Z0-9.-]+", self.hostname), "Set the one allowed API hostname")
        return json.dumps([self.hostname.lower(), self.secret])


def public_cred(c):
    return {k: c[k] for k in ["id", "name", "provider", "last_used_at", "created_at"]}


def store(db, w, name, provider, value):
    return public_cred(
        add(
            db,
            creds,
            name=name,
            provider=provider,
            workspace_id=w.workspace_id,
            created_by=w.user_id,
            encrypted_data=seal(value),
            encryption_key_version=1,
        )
    )


def get(db, w, id):
    return require(one(db, creds, creds.c.workspace_id == w.workspace_id, creds.c.id == id))


@api.get("/credentials")
def listing(w=Workspace, db=DB):
    return [public_cred(x) for x in rows(db, creds, creds.c.workspace_id == w.workspace_id)]


@api.get("/integrations")
def providers(w=Workspace):
    return ["openai", "telegram", "google", "gmail", "bearer", "basic", "api_key", "webhook"]


def verify(provider, value):
    if provider == "telegram":
        return telegram(value)
    if provider == "openai":
        call(
            "GET", "https://api.openai.com/v1/models", headers={"Authorization": "Bearer " + value}
        )
    if provider in {"google", "gmail"}:
        refresh(value)
    return "Credential decrypted" if provider not in ["openai", "google", "gmail"] else "Connected"


@api.post("/integrations/telegram/verify")
def bot(data: Secret, w=Workspace):
    return {"message": telegram(data.secret)}


@api.post("/credentials")
def create(data: Secret, w=Workspace, db=DB):
    check(
        data.provider in providers(w) and data.provider not in {"google", "gmail"},
        "Use OAuth to connect Google",
    )
    if data.provider == "telegram":
        telegram(data.secret)
    return store(db, w, data.name, data.provider, data.payload())


@api.patch("/credentials/{id}")
def replace(id: str, data: Secret, w=Workspace, db=DB):
    c = get(db, w, id)
    check(data.provider == c.provider not in {"google", "gmail"}, "Provider mismatch")
    if c.provider == "telegram":
        telegram(data.secret)
    return public_cred(edit(db, creds, c.id, name=data.name, encrypted_data=seal(data.payload())))


@api.post("/credentials/{id}/test")
def test(id: str, w=Workspace, db=DB):
    c = get(db, w, id)
    return {"message": verify(c.provider, unseal(c.encrypted_data))}


@api.delete("/credentials/{id}")
@api.post("/integrations/google/disconnect")
def disconnect(id: str, w=Workspace, db=DB):
    c = get(db, w, id)
    if c.provider in {"google", "gmail"}:
        call(
            "POST", "https://oauth2.googleapis.com/revoke", data={"token": unseal(c.encrypted_data)}
        )
    db.execute(creds.delete().where(creds.c.id == id))
    return {"removed": True}


def digest(v):
    return hashlib.sha256(v.encode()).hexdigest()


@api.get("/integrations/google/authorize")
def authorize(w=Workspace, db=DB, service: str = "sheets"):
    check(service in ["gmail", "sheets"], "Invalid service")
    require(
        w.role != "viewer"
        and env("GOOGLE_CLIENT_ID")
        and env("GOOGLE_CLIENT_SECRET")
        and env("GOOGLE_REDIRECT_URI"),
        "Configure Google OAuth client and redirect URI first",
        400,
    )
    state = service + "." + secrets.token_urlsafe(40)
    add(db, oauth, digest=digest(state), workspace_id=w.workspace_id, user_id=w.user_id)
    return {
        "url": "https://accounts.google.com/o/oauth2/v2/auth?"
        + urlencode(
            {
                "client_id": env("GOOGLE_CLIENT_ID"),
                "redirect_uri": env("GOOGLE_REDIRECT_URI"),
                "scope": "https://www.googleapis.com/auth/gmail.metadata"
                if service == "gmail"
                else "https://www.googleapis.com/auth/spreadsheets",
                "response_type": "code",
                "prompt": "consent",
                "access_type": "offline",
                "state": state,
            }
        )
    }


@api.get("/integrations/google/callback")
def callback(code: str, state: str, db=DB):
    x = require(
        db.execute(
            oauth.delete()
            .where(
                oauth.c.digest == digest(state), oauth.c.created_at > now() - timedelta(minutes=10)
            )
            .returning(oauth)
        )
        .mappings()
        .first()
    )
    db.commit()
    w = require(
        one(
            db,
            members,
            members.c.user_id == x.user_id,
            members.c.workspace_id == x.workspace_id,
            members.c.role != "viewer",
        )
    )
    result = google_token(
        grant_type="authorization_code", code=code, redirect_uri=env("GOOGLE_REDIRECT_URI")
    )
    gmail = state.startswith("gmail.")
    check(result.get("refresh_token"), "Reconnect Google and grant offline access")
    store(
        db,
        w,
        "Gmail" if gmail else "Google Sheets",
        "gmail" if gmail else "google",
        result["refresh_token"],
    )
    return RedirectResponse((env("FRONTEND_URL") or "http://localhost:3000") + "/credentials")
