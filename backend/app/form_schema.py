import math
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Element(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,50}$")
    label: str = Field(min_length=1, max_length=100)
    type: Literal[
        "text",
        "email",
        "number",
        "password",
        "textarea",
        "dropdown",
        "radio",
        "checkbox",
        "date",
        "hidden",
    ] = "text"
    required: bool = False
    placeholder: str = ""
    help: str = ""
    default: str = ""
    options: list[str] = Field(default_factory=list, max_length=100)
    min: float | None = None
    max: float | None = None

    @model_validator(mode="after")
    def constraints(self):
        if self.key in {"execution", "formMode", "submittedAt", "constructor", "prototype"}:
            raise ValueError("Reserved field key")
        if self.type == "password" and self.default:
            raise ValueError("Password defaults are disabled")
        if self.type in {"dropdown", "radio"} and (
            not self.options or not all(self.options) or len(set(self.options)) != len(self.options)
        ):
            raise ValueError("Enter unique nonempty options")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("Invalid range")
        if self.default:
            self.value(self.default == "true" if self.type == "checkbox" else self.default)
        return self

    def value(self, v):
        if self.type == "checkbox":
            if type(v) is not bool or (self.required and not v):
                raise ValueError("Check " + self.label)
            return v
        if not isinstance(v, str) or len(v) > 4000:
            raise ValueError("Invalid " + self.label)
        if not v.strip():
            if self.required:
                raise ValueError("Enter " + self.label)
            return ""
        if self.type == "email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            raise ValueError("Invalid email")
        if self.type in {"radio", "dropdown"} and v not in self.options:
            raise ValueError("Invalid option")
        if self.type == "date":
            date.fromisoformat(v)
        if self.type == "number":
            x = float(v)
            if (
                not math.isfinite(x)
                or self.min is not None
                and x < self.min
                or self.max is not None
                and x > self.max
            ):
                raise ValueError("Invalid number")
            return x
        return "[redacted]" if self.type == "password" else v


DEFAULT = {
    "title": "Submit a task",
    "description": "Tell us what you need.",
    "fields": [
        {"key": k, "label": label, "type": t, "required": req}
        for k, label, t, req in [
            ("name", "Your name", "text", True),
            ("email", "Email", "email", True),
            ("task", "Task title", "text", True),
            ("details", "Details", "textarea", False),
        ]
    ],
    "submitLabel": "Submit",
    "successMessage": "Your submission was received.",
    "errorMessage": "The workflow could not finish.",
    "responseMode": "immediately",
    "listenerMinutes": 5,
}


def elements(c):
    if (
        not 1 <= len(c["fields"]) <= 40
        or c["responseMode"] not in ["immediately", "finished"]
        or not 1 <= c["listenerMinutes"] <= 60
    ):
        raise ValueError("Check fields, response mode and listener duration")
    if not all(c[k].strip() for k in ["title", "submitLabel", "successMessage", "errorMessage"]):
        raise ValueError("Enter a title, button label and response messages")
    fields = [Element.model_validate(f) for f in c["fields"]]
    if len({f.key for f in fields}) != len(fields):
        raise ValueError("Field keys must be unique")
    return fields
