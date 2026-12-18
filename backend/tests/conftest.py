import os
import uuid
from pathlib import Path

tmp = Path(".cache")
tmp.mkdir(exist_ok=True)
os.environ.update(
    APP_ENV="development",
    SUPABASE_URL="",
    REDIS_URL="",
    CELERY_BROKER_URL="",
    CELERY_RESULT_BACKEND="",
    DATABASE_URL="sqlite:///" + str(tmp / f"{uuid.uuid4()}.db"),
    OPENAI_API_KEY="",
)
