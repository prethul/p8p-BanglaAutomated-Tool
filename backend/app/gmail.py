from email.utils import parseaddr

from .integrations import DeliveryError, call, refresh

BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


def headers(secret):
    return {"Authorization": "Bearer " + refresh(secret)}


def baseline(secret):
    return call("GET", BASE + "/profile", headers=headers(secret))["historyId"]


def changes(secret, cursor, c):
    auth = headers(secret)
    # Advance only through a complete page. History IDs are ordered and exclusive.
    page = call(
        "GET",
        BASE + "/history",
        headers=auth,
        params={
            "startHistoryId": cursor,
            "historyTypes": "messageAdded",
            "labelId": "INBOX",
            "maxResults": 50,
        },
    )
    records = page.get("history", [])
    messages = []
    for record in records:
        for added in record.get("messagesAdded", []):
            mid = added["message"]["id"]
            try:
                msg = call(
                    "GET",
                    BASE + "/messages/" + mid,
                    headers=auth,
                    params=[
                        ("format", "metadata"),
                        *[("metadataHeaders", k) for k in ["Subject", "From", "Date"]],
                    ],
                )
            except DeliveryError as e:
                if "HTTP 404" in str(e):
                    continue
                raise
            if "INBOX" not in msg.get("labelIds", []):
                continue
            fields = {
                h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])
            }
            subject = fields.get("subject") or "(No subject)"
            sender = fields.get("from", "")
            if c["sender"] and parseaddr(sender)[1].casefold() != c["sender"].strip().casefold():
                continue
            if c["subjectContains"].casefold() not in subject.casefold():
                continue
            messages.append(
                {
                    "messageId": mid,
                    "subject": subject,
                    "sender": sender,
                    "date": fields.get("date", ""),
                }
            )
    return messages, records[-1]["id"] if page.get("nextPageToken") and records else page[
        "historyId"
    ]
