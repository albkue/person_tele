import os
from pathlib import Path

import yaml
from dotenv import load_dotenv


def load_config() -> dict:
    """Load YAML config plus env settings (secrets stay in env, never in YAML)."""
    load_dotenv()
    path = Path(os.getenv("SOURCES_PATH", "config/sources.yaml"))
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    jobs_path = Path(os.getenv("JOBS_PATH", "config/jobs.yaml"))
    cfg["jobs"] = yaml.safe_load(jobs_path.read_text(encoding="utf-8"))
    cfg["env"] = {
        "token": os.getenv("TELEGRAM_BOT_TOKEN", ""),
        "chat_id": os.getenv("TELEGRAM_CHAT_ID", ""),
        "db_path": os.getenv("DB_PATH", "data/news_digest.db"),
        "worker_url": os.getenv("WORKER_URL", "").rstrip("/"),
        "worker_secret": os.getenv("WORKER_SECRET", ""),
    }
    return cfg
