"""Optional read-only provider checks. Run with uv run python -m checks.live."""

import os
import sys

from app.ai import agent
from app.graph import registry
from app.integrations import sheets, telegram


def main():
    actions = {
        "telegram": lambda: telegram(os.environ["CHECK_BOT_TOKEN"]),
        "sheets": lambda: sheets(
            os.environ["CHECK_SHEETS_REFRESH"],
            registry["google_sheets"]
            | {
                "spreadsheetId": os.environ["CHECK_SHEET_ID"],
                "sheetName": os.environ.get("CHECK_TAB", "Sheet1"),
                "range": "A1:A1",
            },
        ),
        "openai": lambda: agent(
            os.environ["OPENAI_API_KEY"],
            registry["ai_agent"]
            | {
                "prompt": "Reply with the single word ready.",
                "maxTokens": 64,
            },
        ),
    }
    if not sys.argv[1:] or not set(sys.argv[1:]) <= actions.keys():
        raise SystemExit("Choose one or more checks from telegram, sheets and openai")
    for name in sys.argv[1:]:
        try:
            if not actions[name]():
                raise ValueError("Empty response")
        except Exception as exc:
            raise SystemExit(
                f"{name} failed ({type(exc).__name__}). Check credentials and configuration."
            ) from None
        print(name, "responded")


if __name__ == "__main__":
    main()
