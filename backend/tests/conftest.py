import os,tempfile,time,uuid
from pathlib import Path
tmp=Path(".cache")
tmp.mkdir(exist_ok=True)
os.environ.update(APP_ENV="development",SUPABASE_URL="",REDIS_URL="",DATABASE_URL="sqlite:///"+str(tmp/f"{uuid.uuid4()}.db"),OPENAI_API_KEY="")
