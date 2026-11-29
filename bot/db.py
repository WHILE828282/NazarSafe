import os
import time
from dataclasses import dataclass

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id        INTEGER PRIMARY KEY,
    notify_edits   INTEGER NOT NULL DEFAULT 1,
    notify_deletes INTEGER NOT NULL DEFAULT 1,
    save_timed     INTEGER NOT NULL DEFAULT 1,
    created_at     INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS connections (
    id         TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    is_enabled INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    connection_id TEXT    NOT NULL,
    chat_id       INTEGER NOT NULL,
    message_id    INTEGER NOT NULL,
    from_id       INTEGER,
    from_name     TEXT,
    text          TEXT,
    media_type    TEXT,
    file_id       TEXT,
    created_at    INTEGER NOT NULL,
    PRIMARY KEY (connection_id, chat_id, message_id)
);
CREATE INDEX IF NOT EXISTS idx_messages_created ON messages(created_at);
"""


@dataclass
class StoredMessage:
    connection_id: str
    chat_id: int
    message_id: int
    from_id: int | None
    from_name: str | None
    text: str | None
    media_type: str | None
    file_id: str | None
    created_at: int


@dataclass
class UserSettings:
    user_id: int
    notify_edits: bool
    notify_deletes: bool
    save_timed: bool


class Database:
    def __init__(self, path: str):
        self.path = path
        self.conn: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL")
        await self.conn.executescript(SCHEMA)
        await self.conn.commit()

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()

    # --- users ---
    async def ensure_user(self, user_id: int) -> None:
        await self.conn.execute(
            "INSERT OR IGNORE INTO users(user_id, created_at) VALUES (?, ?)",
            (user_id, int(time.time())),
        )
        await self.conn.commit()

    async def get_settings(self, user_id: int) -> UserSettings:
        await self.ensure_user(user_id)
        async with self.conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (user_id,)
        ) as cur:
            r = await cur.fetchone()
        return UserSettings(
            r["user_id"], bool(r["notify_edits"]), bool(r["notify_deletes"]), bool(r["save_timed"])
        )

    async def toggle_setting(self, user_id: int, field: str) -> None:
        if field not in {"notify_edits", "notify_deletes", "save_timed"}:
            raise ValueError(field)
        await self.ensure_user(user_id)
        await self.conn.execute(
            f"UPDATE users SET {field} = 1 - {field} WHERE user_id = ?", (user_id,)
        )
        await self.conn.commit()

    # --- connections ---
    async def upsert_connection(self, conn_id: str, user_id: int, enabled: bool) -> None:
        await self.ensure_user(user_id)
        await self.conn.execute(
            "INSERT INTO connections(id, user_id, is_enabled, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET user_id=excluded.user_id, "
            "is_enabled=excluded.is_enabled, updated_at=excluded.updated_at",
            (conn_id, user_id, int(enabled), int(time.time())),
        )
        await self.conn.commit()

    async def get_connection_owner(self, conn_id: str) -> int | None:
        async with self.conn.execute(
            "SELECT user_id FROM connections WHERE id = ? AND is_enabled = 1", (conn_id,)
        ) as cur:
            r = await cur.fetchone()
        return r["user_id"] if r else None

    async def is_connected(self, user_id: int) -> bool:
        async with self.conn.execute(
            "SELECT 1 FROM connections WHERE user_id = ? AND is_enabled = 1", (user_id,)
        ) as cur:
            return await cur.fetchone() is not None

    # --- messages ---
    async def save_message(self, m: StoredMessage) -> None:
        await self.conn.execute(
            "INSERT OR REPLACE INTO messages VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (m.connection_id, m.chat_id, m.message_id, m.from_id, m.from_name,
             m.text, m.media_type, m.file_id, m.created_at),
        )
        await self.conn.commit()

    async def get_message(self, conn_id: str, chat_id: int, message_id: int) -> StoredMessage | None:
        async with self.conn.execute(
            "SELECT * FROM messages WHERE connection_id=? AND chat_id=? AND message_id=?",
            (conn_id, chat_id, message_id),
        ) as cur:
            r = await cur.fetchone()
        return StoredMessage(**dict(r)) if r else None

    async def delete_message(self, conn_id: str, chat_id: int, message_id: int) -> None:
        await self.conn.execute(
            "DELETE FROM messages WHERE connection_id=? AND chat_id=? AND message_id=?",
            (conn_id, chat_id, message_id),
        )
        await self.conn.commit()

    async def cleanup(self, retention_days: int) -> int:
        cutoff = int(time.time()) - retention_days * 86400
        cur = await self.conn.execute("DELETE FROM messages WHERE created_at < ?", (cutoff,))
        await self.conn.commit()
        return cur.rowcount

    async def stats(self) -> dict[str, int]:
        out = {}
        for key, sql in {
            "users": "SELECT COUNT(*) FROM users",
            "connected": "SELECT COUNT(DISTINCT user_id) FROM connections WHERE is_enabled=1",
            "messages": "SELECT COUNT(*) FROM messages",
        }.items():
            async with self.conn.execute(sql) as cur:
                out[key] = (await cur.fetchone())[0]
        return out
