"""تخزين المستخدمين والنقاط والدعوات والمحادثات والذاكرة والتقييمات والمشاريع.

باكندين:
  * **Turso / libSQL** لما `DB_URL` يكون متظبط في البيئة (بيانات بتفضل بعد النشر).
  * **SQLite محلي** (aiosqlite) لما `DB_URL` فاضي — للاختبارات والتشغيل المحلي.

نفس الـ API العام في الحالتين؛ الفرق بس في طبقة الاتصال تحت.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite

try:  # اختياري: مش محتاجينه لو شغالين SQLite محلي
    import libsql_client
except Exception:  # noqa: BLE001 - المكتبة اختيارية
    libsql_client = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id           INTEGER PRIMARY KEY,
    username          TEXT    NOT NULL DEFAULT '',
    first_name        TEXT    NOT NULL DEFAULT '',
    credits           INTEGER NOT NULL DEFAULT 0,
    referred_by       INTEGER,
    referral_count    INTEGER NOT NULL DEFAULT 0,
    referral_awarded  INTEGER NOT NULL DEFAULT 0,
    banned            INTEGER NOT NULL DEFAULT 0,
    used_total        INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT    NOT NULL,
    last_seen         TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_users_referred ON users (referred_by);
CREATE INDEX IF NOT EXISTS idx_users_last_seen ON users (last_seen DESC);

CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    role        TEXT    NOT NULL,
    content     TEXT    NOT NULL,
    created_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_user ON messages (user_id, id DESC);

CREATE TABLE IF NOT EXISTS feedback (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    prompt      TEXT    NOT NULL,
    answer      TEXT    NOT NULL,
    rating      INTEGER,
    created_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_feedback_user ON feedback (user_id, id DESC);

CREATE TABLE IF NOT EXISTS facts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    fact        TEXT    NOT NULL,
    created_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_facts_user ON facts (user_id, id DESC);

CREATE TABLE IF NOT EXISTS projects (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    kind        TEXT    NOT NULL,
    title       TEXT    NOT NULL,
    rel_path    TEXT    NOT NULL,
    token       TEXT    NOT NULL UNIQUE,
    created_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_projects_user ON projects (user_id, id DESC);

CREATE TABLE IF NOT EXISTS prefs (
    user_id     INTEGER NOT NULL,
    key         TEXT    NOT NULL,
    value       TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL,
    PRIMARY KEY (user_id, key)
);

CREATE TABLE IF NOT EXISTS usage (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    action      TEXT    NOT NULL,
    cost        INTEGER NOT NULL,
    created_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usage_action ON usage (action);

CREATE TABLE IF NOT EXISTS conversations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    title       TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_conversations_user ON conversations (user_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS reminders (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    text        TEXT    NOT NULL,
    due_at      TEXT    NOT NULL,
    sent        INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reminders_due ON reminders (sent, due_at);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _split_statements(script: str) -> list[str]:
    """يقسّم سكريبت SQL لتصريحات منفصلة (مفيش فاصلة منقوطة جوه نصوص عندنا)."""
    statements: list[str] = []
    for chunk in script.split(";"):
        lines = [line for line in chunk.splitlines() if not line.strip().startswith("--")]
        statement = "\n".join(lines).strip()
        if statement:
            statements.append(statement)
    return statements


def _host(url: str) -> str:
    """اسم الهوست بس، من غير أي توكن (للسجلات والأخطاء)."""
    host = re.sub(r"^[a-z]+://", "", url or "").split("/")[0]
    return host or "?"


class Row(dict):
    """صف بيتقرأ بالمفتاح أو بالترتيب زي aiosqlite.Row."""

    def __getitem__(self, key):  # type: ignore[override]
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class _Cursor:
    """شكل مبسّط من cursor: fetchone / fetchall / rowcount / lastrowid."""

    def __init__(
        self, rows: list[Row], rowcount: int = 0, lastrowid: int | None = None
    ) -> None:
        self._rows = rows
        self._index = 0
        self.rowcount = rowcount
        self.lastrowid = int(lastrowid) if lastrowid is not None else 0

    async def fetchone(self) -> Row | None:
        if self._index >= len(self._rows):
            return None
        row = self._rows[self._index]
        self._index += 1
        return row

    async def fetchall(self) -> list[Row]:
        rows = self._rows[self._index :]
        self._index = len(self._rows)
        return rows


class LibsqlConnection:
    """غلاف حوالين libsql-client بنفس شكل اتصال aiosqlite اللي الكود بيستخدمه.

    libsql-client مش عنده commit (كل تصريح بيتنفذ لوحده) ولا executescript،
    فبنوفّرهم هنا: commit بتبقى no-op، وexecutescript بيقسّم ويبعت batch واحد.
    """

    backend = "libsql"

    def __init__(self, client) -> None:
        self._client = client

    async def execute(self, sql: str, params: tuple = ()) -> _Cursor:
        args = list(params) if params else None
        result = await self._client.execute(sql, args)
        rows = [Row(zip(result.columns, values)) for values in result.rows]
        return _Cursor(
            rows,
            rowcount=int(result.rows_affected or 0),
            lastrowid=result.last_insert_rowid,
        )

    async def executescript(self, script: str) -> None:
        statements = _split_statements(script)
        if not statements:
            return
        try:
            await self._client.batch(statements)
        except Exception:  # noqa: BLE001 - batch ممكن يكون مش مدعوم؛ ننفّذ واحد واحد
            for statement in statements:
                await self._client.execute(statement)

    async def commit(self) -> None:
        """مش محتاجة: كل تصريح بيتعمل commit لوحده في libSQL."""
        return None

    async def close(self) -> None:
        await self._client.close()


class Database:
    backend = "sqlite"
    last_error = ""

    def __init__(self, path: Path, url: str = "", auth_token: str = "") -> None:
        self.path = path
        self.url = (url or "").strip()
        self.auth_token = (auth_token or "").strip()
        self.last_error = ""
        self._conn: aiosqlite.Connection | LibsqlConnection | None = None

    @property
    def conn(self) -> aiosqlite.Connection | LibsqlConnection:
        if self._conn is None:
            raise RuntimeError("قاعدة البيانات مش متصلة، نادِ connect() الأول")
        return self._conn

    async def connect(self) -> None:
        """بيوصل Turso لو DB_URL موجود، وإلا SQLite محلي.

        لو Turso فشل لأي سبب، البوت ميقفش: بنرجع لـ SQLite محلي وبنكتب الخطأ
        في اللوج، و/healthz بيوضّح الباكند الشغال.
        """
        if self.url:
            last_error: Exception | None = None
            for attempt in range(1, 4):
                try:
                    self._conn = await self._connect_libsql()
                    self.backend = "libsql"
                    self.last_error = ""
                    break
                except Exception as exc:  # noqa: BLE001 - مانكسرش البوت
                    last_error = exc
                    self._conn = None
                    logger.warning(
                        "محاولة %s/3 للاتصال بـ Turso (%s) فشلت: %s",
                        attempt,
                        _host(self.url),
                        exc,
                    )
                    if attempt < 3:
                        await asyncio.sleep(1.5 * attempt)
            if self._conn is None:
                self.backend = "sqlite"
                self.last_error = f"{type(last_error).__name__}: {last_error}"
                logger.error(
                    "الاتصال بـ Turso فشل بعد 3 محاولات (%s): %s — رجوع لـ SQLite محلي",
                    _host(self.url),
                    last_error,
                )

        if self._conn is None:
            await self._connect_sqlite()
            self.backend = "sqlite"

        try:
            await self.conn.executescript(SCHEMA)
            await self._migrate()
            await self.conn.commit()
        except Exception:
            if self.backend == "libsql":
                logger.exception("تهيئة جداول Turso فشلت — رجوع لـ SQLite محلي")
                try:
                    await self.conn.close()
                except Exception:  # noqa: BLE001
                    pass
                self._conn = None
                await self._connect_sqlite()
                self.backend = "sqlite"
                await self.conn.executescript(SCHEMA)
                await self._migrate()
                await self.conn.commit()
            else:
                raise
        logger.info("قاعدة البيانات جاهزة (backend=%s)", self.backend)

    async def _connect_sqlite(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = await aiosqlite.connect(self.path)
        self._conn.row_factory = aiosqlite.Row

    async def _connect_libsql(self) -> LibsqlConnection:
        if libsql_client is None:
            raise RuntimeError("libsql-client مش متثبت — ضيفه في requirements.txt")
        url = self.url
        if url.startswith("libsql://"):
            # libsql-client بيستخدم Hrana over HTTP على https، مش WebSocket.
            url = "https://" + url[len("libsql://") :]
        client = libsql_client.create_client(url, auth_token=self.auth_token or None)
        if inspect.isawaitable(client):  # إصدارات أحدث بترجّع awaitable
            client = await client
        connection = LibsqlConnection(client)
        try:
            await connection.execute("SELECT 1 AS ok")
        except Exception:
            await connection.close()
            raise
        return connection

    async def _migrate(self) -> None:
        """ترقيات خفيفة للقواعد القديمة (بدون فقدان بيانات)."""
        cursor = await self.conn.execute("PRAGMA table_info(messages)")
        columns = {row[1] for row in await cursor.fetchall()}
        if "conv_id" not in columns:
            await self.conn.execute(
                "ALTER TABLE messages ADD COLUMN conv_id INTEGER NOT NULL DEFAULT 0"
            )

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def _fetchone(self, sql: str, params: tuple = ()) -> dict | None:
        cursor = await self.conn.execute(sql, params)
        row = await cursor.fetchone()
        return dict(row) if row else None

    async def _fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        cursor = await self.conn.execute(sql, params)
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def _scalar(self, sql: str, params: tuple = ()) -> int:
        cursor = await self.conn.execute(sql, params)
        row = await cursor.fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    # ───────────── المستخدمون والنقاط ─────────────

    async def ensure_user(
        self,
        user_id: int,
        username: str = "",
        first_name: str = "",
        welcome_credits: int = 0,
        referred_by: int | None = None,
    ) -> tuple[dict, bool]:
        """ينشئ المستخدم لو جديد (بهدية الترحيب) أو يحدّث آخر ظهور. يرجع (المستخدم، هل جديد؟)."""
        now = _now()
        clean_username = (username or "").strip().lstrip("@")[:64]
        clean_name = (first_name or "").strip()[:128]

        cursor = await self.conn.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
        exists = await cursor.fetchone() is not None

        is_new = False
        if not exists:
            cursor = await self.conn.execute(
                "INSERT OR IGNORE INTO users"
                " (user_id, username, first_name, credits, referred_by, created_at, last_seen)"
                " VALUES (?, ?, ?, ?, NULL, ?, ?)",
                (user_id, clean_username, clean_name, max(0, int(welcome_credits)), now, now),
            )
            is_new = cursor.rowcount > 0
            if is_new and referred_by and int(referred_by) != int(user_id):
                referrer = await self._fetchone(
                    "SELECT user_id FROM users WHERE user_id = ? AND banned = 0",
                    (int(referred_by),),
                )
                if referrer:
                    await self.conn.execute(
                        "UPDATE users SET referred_by = ? WHERE user_id = ? AND referred_by IS NULL",
                        (int(referred_by), user_id),
                    )
            await self.conn.commit()
        else:
            await self.conn.execute(
                "UPDATE users SET username = ?, first_name = ?, last_seen = ? WHERE user_id = ?",
                (clean_username, clean_name, now, user_id),
            )
            await self.conn.commit()

        user = await self.get_user(user_id)
        assert user is not None
        return user, is_new

    async def get_user(self, user_id: int) -> dict | None:
        return await self._fetchone("SELECT * FROM users WHERE user_id = ?", (user_id,))

    async def try_spend(self, user_id: int, cost: int) -> bool:
        """يخصم النقاط ذريًا فقط لو الرصيد كافي والحساب مش موقوف."""
        cost = int(cost)
        if cost <= 0:
            return True
        cursor = await self.conn.execute(
            "UPDATE users SET credits = credits - ?, used_total = used_total + ?"
            " WHERE user_id = ? AND credits >= ? AND banned = 0",
            (cost, cost, user_id, cost),
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def add_credits(self, user_id: int, delta: int) -> int:
        delta = int(delta)
        await self.conn.execute(
            "UPDATE users SET credits = MAX(0, credits + ?) WHERE user_id = ?",
            (delta, user_id),
        )
        await self.conn.commit()
        return await self._scalar("SELECT credits FROM users WHERE user_id = ?", (user_id,))

    async def set_credits(self, user_id: int, value: int) -> int | None:
        value = max(0, min(10_000_000, int(value)))
        cursor = await self.conn.execute(
            "UPDATE users SET credits = ? WHERE user_id = ?", (value, user_id)
        )
        await self.conn.commit()
        return value if cursor.rowcount > 0 else None

    async def set_banned(self, user_id: int, banned: bool) -> bool:
        cursor = await self.conn.execute(
            "UPDATE users SET banned = ? WHERE user_id = ?", (1 if banned else 0, user_id)
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def confirm_referral(self, user_id: int, reward: int) -> tuple[int, int] | None:
        """لما عضو مدعو يعمل أول عملية ناجحة: يدّي الداعي مكافأة مرة واحدة فقط."""
        row = await self._fetchone(
            "SELECT referred_by, referral_awarded FROM users WHERE user_id = ?", (user_id,)
        )
        if not row or not row["referred_by"] or row["referral_awarded"] != 0:
            return None
        referrer_id = int(row["referred_by"])

        referrer = await self._fetchone(
            "SELECT user_id FROM users WHERE user_id = ? AND banned = 0", (referrer_id,)
        )
        cursor = await self.conn.execute(
            "UPDATE users SET referral_awarded = ? WHERE user_id = ? AND referral_awarded = 0",
            (1 if referrer else 2, user_id),
        )
        if cursor.rowcount == 0:
            await self.conn.commit()
            return None
        if not referrer:
            await self.conn.commit()
            return None

        reward = max(0, int(reward))
        await self.conn.execute(
            "UPDATE users SET credits = credits + ?, referral_count = referral_count + 1"
            " WHERE user_id = ?",
            (reward, referrer_id),
        )
        await self.conn.commit()
        return referrer_id, reward

    async def record_usage(self, user_id: int, action: str, cost: int) -> None:
        await self.conn.execute(
            "INSERT INTO usage (user_id, action, cost, created_at) VALUES (?, ?, ?, ?)",
            (user_id, action, max(0, int(cost)), _now()),
        )
        await self.conn.commit()

    async def user_profile(self, user_id: int) -> dict:
        user = await self.get_user(user_id)
        if not user:
            return {}
        user["facts_count"] = await self._scalar(
            "SELECT COUNT(*) FROM facts WHERE user_id = ?", (user_id,)
        )
        user["projects_count"] = await self._scalar(
            "SELECT COUNT(*) FROM projects WHERE user_id = ?", (user_id,)
        )
        user["messages_count"] = await self._scalar(
            "SELECT COUNT(*) FROM messages WHERE user_id = ?", (user_id,)
        )
        user["invited_count"] = await self._scalar(
            "SELECT COUNT(*) FROM users WHERE referred_by = ?", (user_id,)
        )
        return user

    async def list_users(self, query: str = "", limit: int = 50, offset: int = 0) -> dict:
        q = (query or "").strip()
        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))
        where = ""
        params: list = []
        if q:
            like = f"%{q}%"
            where = (
                "WHERE CAST(user_id AS TEXT) LIKE ? OR username LIKE ? OR first_name LIKE ?"
            )
            params = [like, like, like]
        total = await self._scalar(f"SELECT COUNT(*) FROM users {where}", tuple(params))
        rows = await self._fetchall(
            f"SELECT * FROM users {where} ORDER BY last_seen DESC, user_id DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        )
        return {"total": total, "users": rows, "limit": limit, "offset": offset}

    async def top_referrers(self, limit: int = 5) -> list[dict]:
        return await self._fetchall(
            "SELECT user_id, username, first_name, referral_count, credits FROM users"
            " WHERE referral_count > 0 ORDER BY referral_count DESC, user_id ASC LIMIT ?",
            (int(limit),),
        )

    async def all_user_ids(self, limit: int = 2000, include_banned: bool = False) -> list[int]:
        where = "" if include_banned else "WHERE banned = 0"
        rows = await self._fetchall(
            f"SELECT user_id FROM users {where} ORDER BY last_seen DESC LIMIT ?", (int(limit),)
        )
        return [int(row["user_id"]) for row in rows]

    # ───────────── المحادثة ─────────────

    async def add_message(
        self, user_id: int, role: str, content: str, conv_id: int = 0
    ) -> None:
        await self.conn.execute(
            "INSERT INTO messages (user_id, role, content, created_at, conv_id)"
            " VALUES (?, ?, ?, ?, ?)",
            (user_id, role, content, _now(), int(conv_id)),
        )
        await self.conn.commit()

    async def history(self, user_id: int, limit: int = 12, conv_id: int = 0) -> list[dict]:
        rows = await self._fetchall(
            "SELECT role, content FROM messages WHERE user_id = ? AND conv_id = ?"
            " ORDER BY id DESC LIMIT ?",
            (user_id, int(conv_id), limit),
        )
        return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    async def clear_history(self, user_id: int, conv_id: int | None = None) -> int:
        if conv_id is None:
            cursor = await self.conn.execute(
                "DELETE FROM messages WHERE user_id = ?", (user_id,)
            )
        else:
            cursor = await self.conn.execute(
                "DELETE FROM messages WHERE user_id = ? AND conv_id = ?",
                (user_id, int(conv_id)),
            )
        await self.conn.commit()
        return cursor.rowcount

    # ───────────── المحادثات المتعددة ─────────────

    async def new_conversation(self, user_id: int, title: str = "") -> dict:
        now = _now()
        cursor = await self.conn.execute(
            "INSERT INTO conversations (user_id, title, created_at, updated_at)"
            " VALUES (?, ?, ?, ?)",
            (user_id, title.strip()[:80], now, now),
        )
        await self.conn.commit()
        return {"id": int(cursor.lastrowid), "title": title.strip()[:80], "updated_at": now}

    async def touch_conversation(self, conv_id: int, title: str = "") -> None:
        if title:
            await self.conn.execute(
                "UPDATE conversations SET updated_at = ?, title = ? WHERE id = ?",
                (_now(), title.strip()[:80], int(conv_id)),
            )
        else:
            await self.conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?", (_now(), int(conv_id))
            )
        await self.conn.commit()

    async def list_conversations(self, user_id: int, limit: int = 10) -> list[dict]:
        return await self._fetchall(
            "SELECT c.id, c.title, c.updated_at,"
            " (SELECT COUNT(*) FROM messages m WHERE m.conv_id = c.id) AS messages"
            " FROM conversations c WHERE c.user_id = ? ORDER BY c.updated_at DESC LIMIT ?",
            (user_id, int(limit)),
        )

    async def get_conversation(self, user_id: int, conv_id: int) -> dict | None:
        return await self._fetchone(
            "SELECT * FROM conversations WHERE id = ? AND user_id = ?",
            (int(conv_id), user_id),
        )

    async def delete_conversation(self, user_id: int, conv_id: int) -> None:
        await self.conn.execute(
            "DELETE FROM messages WHERE user_id = ? AND conv_id = ?", (user_id, int(conv_id))
        )
        await self.conn.execute(
            "DELETE FROM conversations WHERE id = ? AND user_id = ?", (int(conv_id), user_id)
        )
        await self.conn.commit()

    # ───────────── التذكيرات ─────────────

    async def add_reminder(self, user_id: int, text: str, due_at: str) -> int:
        cursor = await self.conn.execute(
            "INSERT INTO reminders (user_id, text, due_at, created_at) VALUES (?, ?, ?, ?)",
            (user_id, text.strip()[:500], due_at, _now()),
        )
        await self.conn.commit()
        return int(cursor.lastrowid)

    async def due_reminders(self, now_iso: str, limit: int = 20) -> list[dict]:
        return await self._fetchall(
            "SELECT id, user_id, text, due_at FROM reminders"
            " WHERE sent = 0 AND due_at <= ? ORDER BY due_at LIMIT ?",
            (now_iso, int(limit)),
        )

    async def mark_reminder_sent(self, reminder_id: int) -> None:
        await self.conn.execute("UPDATE reminders SET sent = 1 WHERE id = ?", (int(reminder_id),))
        await self.conn.commit()

    async def user_reminders(self, user_id: int, limit: int = 10) -> list[dict]:
        return await self._fetchall(
            "SELECT id, text, due_at FROM reminders WHERE user_id = ? AND sent = 0"
            " ORDER BY due_at LIMIT ?",
            (user_id, int(limit)),
        )

    async def delete_reminder(self, user_id: int, reminder_id: int) -> bool:
        cursor = await self.conn.execute(
            "DELETE FROM reminders WHERE id = ? AND user_id = ?", (int(reminder_id), user_id)
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    # ───────────── التقييمات (بيانات التدريب) ─────────────

    async def add_feedback(self, user_id: int, prompt: str, answer: str) -> int:
        cursor = await self.conn.execute(
            "INSERT INTO feedback (user_id, prompt, answer, created_at) VALUES (?, ?, ?, ?)",
            (user_id, prompt, answer, _now()),
        )
        await self.conn.commit()
        return int(cursor.lastrowid)

    async def set_feedback_rating(self, feedback_id: int, user_id: int, rating: int) -> bool:
        cursor = await self.conn.execute(
            "UPDATE feedback SET rating = ? WHERE id = ? AND user_id = ? AND rating IS NULL",
            (rating, feedback_id, user_id),
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def export_feedback(self, min_rating: int = 1) -> list[dict]:
        return await self._fetchall(
            "SELECT prompt, answer, rating FROM feedback"
            " WHERE rating IS NOT NULL AND rating >= ? ORDER BY id ASC",
            (min_rating,),
        )

    async def recent_feedback(self, limit: int = 40, rating: int | None = None) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        if rating in (-1, 1):
            return await self._fetchall(
                "SELECT f.id, f.user_id, f.prompt, f.answer, f.rating, f.created_at, u.username, u.first_name"
                " FROM feedback f LEFT JOIN users u ON u.user_id = f.user_id"
                " WHERE f.rating = ? ORDER BY f.id DESC LIMIT ?",
                (rating, limit),
            )
        return await self._fetchall(
            "SELECT f.id, f.user_id, f.prompt, f.answer, f.rating, f.created_at, u.username, u.first_name"
            " FROM feedback f LEFT JOIN users u ON u.user_id = f.user_id"
            " WHERE f.rating IS NOT NULL ORDER BY f.id DESC LIMIT ?",
            (limit,),
        )

    async def count_feedback(self, min_rating: int = 1) -> int:
        return await self._scalar(
            "SELECT COUNT(*) FROM feedback WHERE rating IS NOT NULL AND rating >= ?",
            (min_rating,),
        )

    # ───────────── الذاكرة (حقائق عن المستخدم) ─────────────

    async def add_fact(self, user_id: int, fact: str) -> int:
        cursor = await self.conn.execute(
            "INSERT INTO facts (user_id, fact, created_at) VALUES (?, ?, ?)",
            (user_id, fact, _now()),
        )
        await self.conn.commit()
        return int(cursor.lastrowid)

    async def facts_with_ids(self, user_id: int, limit: int = 50) -> list[dict]:
        return await self._fetchall(
            "SELECT id, fact, created_at FROM facts WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, int(limit)),
        )

    async def list_facts(self, user_id: int, limit: int = 20) -> list[str]:
        rows = await self.facts_with_ids(user_id, limit)
        return [row["fact"] for row in rows]

    async def delete_fact(self, user_id: int, fact_id: int) -> bool:
        cursor = await self.conn.execute(
            "DELETE FROM facts WHERE id = ? AND user_id = ?", (int(fact_id), user_id)
        )
        await self.conn.commit()
        return cursor.rowcount > 0

    async def relevant_facts(self, user_id: int, query: str, limit: int = 5) -> list[str]:
        words = [
            word
            for word in re.findall(r"[\w\u0600-\u06FF]{3,}", query or "")
            if len(word) >= 3
        ][:8]
        if not words:
            return await self.list_facts(user_id, limit)

        clause = " OR ".join("fact LIKE ?" for _ in words)
        params: list = [user_id, *(f"%{word}%" for word in words), limit]
        rows = await self._fetchall(
            f"SELECT fact FROM facts WHERE user_id = ? AND ({clause}) ORDER BY id DESC LIMIT ?",
            tuple(params),
        )
        return [row["fact"] for row in rows]

    # ───────────── تفضيلات المستخدم ─────────────

    async def get_pref(self, user_id: int, key: str, default: str = "") -> str:
        row = await self._fetchone(
            "SELECT value FROM prefs WHERE user_id = ? AND key = ?", (int(user_id), str(key))
        )
        return str(row["value"]) if row else default

    async def set_pref(self, user_id: int, key: str, value: str) -> None:
        await self.conn.execute(
            "INSERT INTO prefs (user_id, key, value, updated_at) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (int(user_id), str(key), str(value), _now()),
        )
        await self.conn.commit()

    async def delete_pref(self, user_id: int, key: str) -> None:
        await self.conn.execute(
            "DELETE FROM prefs WHERE user_id = ? AND key = ?", (int(user_id), str(key))
        )
        await self.conn.commit()

    # ───────────── المشاريع ─────────────

    async def add_project(
        self, user_id: int, kind: str, title: str, rel_path: str, token: str
    ) -> int:
        cursor = await self.conn.execute(
            "INSERT INTO projects (user_id, kind, title, rel_path, token, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, kind, title, rel_path, token, _now()),
        )
        await self.conn.commit()
        return int(cursor.lastrowid)

    async def project_by_token(self, token: str) -> dict | None:
        return await self._fetchone("SELECT * FROM projects WHERE token = ?", (token,))

    async def user_projects(self, user_id: int, limit: int = 5) -> list[dict]:
        return await self._fetchall(
            "SELECT * FROM projects WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )

    async def recent_projects(self, limit: int = 40) -> list[dict]:
        return await self._fetchall(
            "SELECT p.id, p.user_id, p.kind, p.title, p.rel_path, p.token, p.created_at,"
            " u.username, u.first_name FROM projects p"
            " LEFT JOIN users u ON u.user_id = p.user_id ORDER BY p.id DESC LIMIT ?",
            (int(limit),),
        )

    # ───────────── إحصائيات ─────────────

    async def stats(self) -> dict:
        today = _now()[:10]
        return {
            "users": await self._scalar("SELECT COUNT(*) FROM users"),
            "banned_users": await self._scalar("SELECT COUNT(*) FROM users WHERE banned = 1"),
            "active_today": await self._scalar(
                "SELECT COUNT(*) FROM users WHERE last_seen >= ?", (today,)
            ),
            "new_today": await self._scalar(
                "SELECT COUNT(*) FROM users WHERE created_at >= ?", (today,)
            ),
            "messages": await self._scalar("SELECT COUNT(*) FROM messages"),
            "projects": await self._scalar("SELECT COUNT(*) FROM projects"),
            "facts": await self._scalar("SELECT COUNT(*) FROM facts"),
            "rated_up": await self._scalar(
                "SELECT COUNT(*) FROM feedback WHERE rating = 1"
            ),
            "rated_down": await self._scalar(
                "SELECT COUNT(*) FROM feedback WHERE rating = -1"
            ),
            "referrals": await self._scalar("SELECT COALESCE(SUM(referral_count), 0) FROM users"),
            "credits_left": await self._scalar("SELECT COALESCE(SUM(credits), 0) FROM users"),
            "credits_spent": await self._scalar("SELECT COALESCE(SUM(used_total), 0) FROM users"),
            "usage": await self._fetchall(
                "SELECT action, COUNT(*) AS calls, COALESCE(SUM(cost), 0) AS credits"
                " FROM usage GROUP BY action ORDER BY calls DESC"
            ),
            "top_referrers": await self.top_referrers(5),
            "dataset_examples": await self.count_feedback(1),
        }
