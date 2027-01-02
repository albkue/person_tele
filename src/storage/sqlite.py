import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    url_hash      TEXT NOT NULL UNIQUE,
    source_name   TEXT NOT NULL,
    category      TEXT NOT NULL,
    title         TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    summary       TEXT,
    score         REAL DEFAULT 0.0,
    published_at  TEXT,
    fetched_at    TEXT NOT NULL,
    delivered_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_items_undelivered ON items(delivered_at) WHERE delivered_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_items_fetched_at ON items(fetched_at);
CREATE TABLE IF NOT EXISTS source_health (
    source_name          TEXT PRIMARY KEY,
    consecutive_failures INTEGER DEFAULT 0,
    last_success_at      TEXT,
    last_error           TEXT
);
CREATE TABLE IF NOT EXISTS run_logs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at         TEXT NOT NULL,
    slot           TEXT NOT NULL,
    sources_ok     INTEGER NOT NULL,
    sources_failed INTEGER NOT NULL,
    items_fetched  INTEGER NOT NULL,
    items_sent     INTEGER NOT NULL,
    duration_ms    INTEGER NOT NULL
);
"""


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SqliteStorage:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def insert_items(self, items) -> int:
        """Insert new items; existing url_hash ignored. Returns count inserted."""
        n = 0
        with self.db:
            for it in items:
                cur = self.db.execute(
                    "INSERT OR IGNORE INTO items (url_hash, source_name, category, title,"
                    " canonical_url, summary, published_at, fetched_at)"
                    " VALUES (?,?,?,?,?,?,?,?)",
                    (it.url_hash, it.source_name, it.category, it.title,
                     it.canonical_url, it.summary, it.published_at, now_utc()),
                )
                n += cur.rowcount
        return n

    def undelivered(self) -> list[dict]:
        rows = self.db.execute("SELECT * FROM items WHERE delivered_at IS NULL")
        return [dict(r) for r in rows]

    def mark_delivered(self, ids: list[int]) -> None:
        with self.db:
            self.db.executemany(
                "UPDATE items SET delivered_at=? WHERE id=?",
                [(now_utc(), i) for i in ids],
            )

    def purge(self, retention_days: int) -> None:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
        with self.db:
            self.db.execute("DELETE FROM items WHERE fetched_at < ?", (cutoff,))

    def record_health(self, source: str, error: str | None) -> int:
        """Update source health; returns consecutive failures."""
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO source_health (source_name) VALUES (?)", (source,)
            )
            if error is None:
                self.db.execute(
                    "UPDATE source_health SET consecutive_failures=0, last_success_at=?,"
                    " last_error=NULL WHERE source_name=?", (now_utc(), source))
            else:
                self.db.execute(
                    "UPDATE source_health SET consecutive_failures=consecutive_failures+1,"
                    " last_error=? WHERE source_name=?", (error[:500], source))
        return self.db.execute(
            "SELECT consecutive_failures FROM source_health WHERE source_name=?", (source,)
        ).fetchone()[0]

    def log_run(self, slot, ok, failed, fetched, sent, duration_ms) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO run_logs (run_at, slot, sources_ok, sources_failed,"
                " items_fetched, items_sent, duration_ms) VALUES (?,?,?,?,?,?,?)",
                (now_utc(), slot, ok, failed, fetched, sent, duration_ms))
