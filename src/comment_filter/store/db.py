from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import threading
import tomllib


def store_path(config: Path | None = None) -> Path:
    path = config or Path("config/default.toml")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return Path(data["store"]["path"])


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._migrate()

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def save_preview(self, site: str, enabled: bool) -> None:
        self._write(
            """
            INSERT INTO site_settings (site, preview) VALUES (?, ?)
            ON CONFLICT(site) DO UPDATE SET preview = excluded.preview
            """,
            (site, int(enabled)),
        )

    def load_preview(self) -> dict[str, bool]:
        rows = self._read("SELECT site, preview FROM site_settings")
        return {row["site"]: bool(row["preview"]) for row in rows}

    def save_comment(
        self,
        item_id: str,
        site: str,
        stage: str,
        text: str,
        category: str,
        confidence: float,
        reason: str,
        work_title: str,
    ) -> None:
        self._write(
            """
            INSERT INTO comments (
                id, site, stage, text, category, confidence, reason, work_title
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                site = excluded.site,
                stage = excluded.stage,
                text = excluded.text,
                category = excluded.category,
                confidence = excluded.confidence,
                reason = excluded.reason,
                work_title = excluded.work_title
            """,
            (item_id, site, stage, text, category, confidence, reason, work_title),
        )

    def remove_comment(self, item_id: str) -> None:
        self._write("DELETE FROM comments WHERE id = ?", (item_id,))

    def load_comments(self) -> list[sqlite3.Row]:
        return self._read(
            """
            SELECT id, site, stage, text, category, confidence, reason, work_title
            FROM comments ORDER BY rowid
            """
        )

    def save_action(
        self,
        item_id: str,
        site: str,
        text: str,
        stage: str,
        delete: bool,
        block: bool,
        preview: bool,
        reason: str,
        hide: bool = False,
    ) -> None:
        self._write(
            """
            INSERT INTO actions (
                item_id, site, text, stage, delete_comment, block_user, hide_comment, preview, reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (item_id, site, text, stage, int(delete), int(block), int(hide), int(preview), reason),
        )

    def load_actions(self) -> list[sqlite3.Row]:
        return self._read(
            """
            SELECT item_id, site, text, stage, delete_comment, block_user, hide_comment, preview, reason
            FROM actions ORDER BY id
            """
        )

    def save_login(self, site: str, logged_in: bool, detail: str) -> None:
        checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self._write(
            """
            INSERT INTO login_status (site, logged_in, checked_at, detail) VALUES (?, ?, ?, ?)
            ON CONFLICT(site) DO UPDATE SET
                logged_in = excluded.logged_in,
                checked_at = excluded.checked_at,
                detail = excluded.detail
            """,
            (site, int(logged_in), checked_at, detail),
        )

    def save_flags(self, site: str, risk: bool, block_note: str) -> None:
        self._write(
            """
            INSERT INTO site_settings (site, preview, risk, block_note) VALUES (?, 1, ?, ?)
            ON CONFLICT(site) DO UPDATE SET
                risk = excluded.risk,
                block_note = excluded.block_note
            """,
            (site, int(risk), block_note),
        )

    def load_flags(self) -> dict[str, tuple[bool, str]]:
        rows = self._read("SELECT site, risk, block_note FROM site_settings")
        return {row["site"]: (bool(row["risk"]), row["block_note"] or "") for row in rows}

    def mark_seen(self, site: str, remote_id: str) -> None:
        self._write("INSERT OR IGNORE INTO seen (site, remote_id) VALUES (?, ?)", (site, remote_id))

    def has_seen(self, site: str, remote_id: str) -> bool:
        rows = self._read("SELECT 1 FROM seen WHERE site = ? AND remote_id = ?", (site, remote_id))
        return bool(rows)

    def load_login(self) -> dict[str, bool]:
        rows = self._read("SELECT site, logged_in FROM login_status")
        return {row["site"]: bool(row["logged_in"]) for row in rows}

    def save_sync(self, site: str, capability: str, ok: bool, detail: str) -> None:
        self._write(
            """
            INSERT INTO sync_state (site, capability, ok, detail) VALUES (?, ?, ?, ?)
            ON CONFLICT(site, capability) DO UPDATE SET
                ok = excluded.ok,
                detail = excluded.detail
            """,
            (site, capability, int(ok), detail),
        )

    def save_gap(self, site: str, capability: str) -> None:
        self._write(
            "INSERT OR IGNORE INTO capability_gap (site, capability) VALUES (?, ?)",
            (site, capability),
        )

    def load_gaps(self) -> list[tuple[str, str]]:
        rows = self._read("SELECT site, capability FROM capability_gap")
        return [(row["site"], row["capability"]) for row in rows]

    def load_sync(self) -> list[tuple[str, str, bool, str]]:
        rows = self._read("SELECT site, capability, ok, detail FROM sync_state")
        return [(row["site"], row["capability"], bool(row["ok"]), row["detail"] or "") for row in rows]

    def get_llm_cache(self, norm_text: str) -> tuple[str, float, str] | None:
        rows = self._read(
            "SELECT category, confidence, reason FROM llm_cache WHERE norm_text = ?",
            (norm_text,),
        )
        if not rows:
            return None
        row = rows[0]
        return row["category"], float(row["confidence"]), row["reason"]

    def put_llm_cache(self, norm_text: str, category: str, confidence: float, reason: str) -> None:
        self._write(
            """
            INSERT INTO llm_cache (norm_text, category, confidence, reason) VALUES (?, ?, ?, ?)
            ON CONFLICT(norm_text) DO UPDATE SET
                category = excluded.category,
                confidence = excluded.confidence,
                reason = excluded.reason
            """,
            (norm_text, category, confidence, reason),
        )

    def _write(self, sql: str, params: tuple = ()) -> None:
        with self._lock:
            self.conn.execute(sql, params)
            self.conn.commit()

    def _read(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self.conn.execute(sql, params))

    def _migrate(self) -> None:
        script = """
            CREATE TABLE IF NOT EXISTS comments (
                id TEXT PRIMARY KEY,
                site TEXT NOT NULL,
                stage TEXT NOT NULL,
                text TEXT NOT NULL,
                category TEXT NOT NULL,
                confidence REAL NOT NULL,
                reason TEXT NOT NULL,
                work_title TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id TEXT NOT NULL,
                site TEXT NOT NULL,
                text TEXT NOT NULL,
                stage TEXT NOT NULL,
                delete_comment INTEGER NOT NULL,
                block_user INTEGER NOT NULL,
                hide_comment INTEGER NOT NULL DEFAULT 0,
                preview INTEGER NOT NULL,
                reason TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sync_state (
                site TEXT NOT NULL,
                capability TEXT NOT NULL,
                ok INTEGER NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (site, capability)
            );
            CREATE TABLE IF NOT EXISTS llm_cache (
                norm_text TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                confidence REAL NOT NULL,
                reason TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS login_status (
                site TEXT PRIMARY KEY,
                logged_in INTEGER NOT NULL,
                checked_at TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS site_settings (
                site TEXT PRIMARY KEY,
                preview INTEGER NOT NULL,
                risk INTEGER NOT NULL DEFAULT 0,
                block_note TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS seen (
                site TEXT NOT NULL,
                remote_id TEXT NOT NULL,
                PRIMARY KEY (site, remote_id)
            );
            CREATE TABLE IF NOT EXISTS capability_gap (
                site TEXT NOT NULL,
                capability TEXT NOT NULL,
                PRIMARY KEY (site, capability)
            );
            """
        with self._lock:
            self.conn.executescript(script)
            columns = {row[1] for row in self.conn.execute("PRAGMA table_info(site_settings)")}
            if "risk" not in columns:
                self.conn.execute("ALTER TABLE site_settings ADD COLUMN risk INTEGER NOT NULL DEFAULT 0")
            if "block_note" not in columns:
                self.conn.execute("ALTER TABLE site_settings ADD COLUMN block_note TEXT NOT NULL DEFAULT ''")
            self.conn.commit()
