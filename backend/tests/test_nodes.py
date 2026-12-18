import json

import httpx
import pytest

from app import ai, integrations
from app.graph import registry
from app.integrations import request_public


def test_pinned_http(monkeypatch):
    monkeypatch.setattr(
        integrations.socket, "getaddrinfo", lambda *a, **kw: [(2, 1, 6, "", ("93.184.216.34", 443))]
    )
    original = httpx.Client

    def handler(req):
        assert req.url.host == "93.184.216.34"
        assert req.extensions["sni_hostname"] == "example.org"
        assert req.headers["host"] == "example.org"
        return httpx.Response(
            200, headers={"Set-Cookie": "hidden"}, stream=httpx.ByteStream(b'{"ok":true}')
        )

    monkeypatch.setattr(
        httpx, "Client", lambda **kw: original(transport=httpx.MockTransport(handler), **kw)
    )
    result = request_public(registry["http_request"] | {"url": "https://example.org"}, "", "")
    assert result["body"]["ok"] and "hidden" not in str(result)


def test_agent_schema(monkeypatch):
    from langchain_core.messages import AIMessage

    class Fake:
        def bind(self, **kwargs):
            return self

        def invoke(self, messages):
            assert messages[0].type == "system"
            return AIMessage(
                content=json.dumps({"amount": 42}),
                usage_metadata={"input_tokens": 4, "output_tokens": 6, "total_tokens": 10},
            )

    monkeypatch.setattr(ai, "model", lambda *args: Fake())
    config = registry["ai_agent"] | {
        "schema": {
            "type": "object",
            "required": ["amount"],
            "properties": {"amount": {"type": "number"}},
        }
    }
    assert ai.agent("", config)["json"]["amount"] == 42
    config["schema"]["required"] = ["absent"]
    with pytest.raises(integrations.DeliveryError):
        ai.agent("", config)
