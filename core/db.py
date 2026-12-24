"""PostgreSQL database for token-based users, multi-provider API keys, project states, and activities."""
import json
import os
from datetime import datetime, timezone
from typing import Optional

import psycopg2
from psycopg2.extras import Json, RealDictCursor

from core.config import AI_STUDIO_CONFIG, SETTINGS_FILE


def _get_dsn() -> str:
    return os.environ.get("DATABASE_URL") or "dbname=craftstudio user=nitanshu"


def _connect():
    conn = psycopg2.connect(_get_dsn(), cursor_factory=RealDictCursor)
    conn.autocommit = True
    return conn


def init_db() -> None:
    """Create users, user_api_keys, project_states, and activities tables in PostgreSQL."""
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                token TEXT NOT NULL UNIQUE,
                display_name TEXT DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );

            CREATE TABLE IF NOT EXISTS user_api_keys (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
                google_ai_studio_key TEXT DEFAULT '',
                pixabay_api_key TEXT DEFAULT '',
                stock_api_key TEXT DEFAULT '',
                fal_api_key TEXT DEFAULT '',
                vertex_project_id TEXT DEFAULT '',
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );

            CREATE TABLE IF NOT EXISTS project_states (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                slug TEXT NOT NULL,
                title TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'working_on',
                last_module TEXT DEFAULT '',
                last_action TEXT DEFAULT '',
                video_url TEXT DEFAULT '',
                youtube_url TEXT DEFAULT '',
                meta_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE (user_id, slug)
            );

            CREATE INDEX IF NOT EXISTS idx_project_states_user_updated
                ON project_states(user_id, updated_at DESC, id DESC);

            CREATE TABLE IF NOT EXISTS activities (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                module TEXT NOT NULL,
                action TEXT NOT NULL,
                topic_or_context TEXT DEFAULT '',
                slug TEXT DEFAULT '',
                payload_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );

            CREATE INDEX IF NOT EXISTS idx_activities_user_created
                ON activities(user_id, id DESC);
            CREATE INDEX IF NOT EXISTS idx_activities_module
                ON activities(user_id, module);
            """
        )


def _fmt_row(row: Optional[dict]) -> Optional[dict]:
    if not row:
        return None
    out = dict(row)
    for k, v in list(out.items()):
        if isinstance(v, datetime):
            out[k] = v.astimezone(timezone.utc).isoformat(timespec="seconds")
    return out


def get_or_create_user(token: Optional[str], display_name: str = "") -> dict:
    """Resolve a simple token into a PostgreSQL user row, creating it on first use."""
    clean = (token or "").strip() or "default"
    dn = display_name.strip()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM users WHERE token = %s", (clean,))
        row = cur.fetchone()
        if row:
            cur.execute(
                """
                UPDATE users
                SET last_seen_at = NOW(),
                    display_name = COALESCE(NULLIF(%s, ''), display_name)
                WHERE id = %s
                RETURNING *
                """,
                (dn, row["id"]),
            )
            row = cur.fetchone()
        else:
            cur.execute(
                "INSERT INTO users (token, display_name) VALUES (%s, %s) RETURNING *",
                (clean, dn or clean),
            )
            row = cur.fetchone()
    return _fmt_row(row) or {}


def _seed_legacy_google_key() -> str:
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE) as f:
                k = json.load(f).get("gemini_api_key", "")
                if k:
                    return k
        except Exception:
            pass
    if os.path.exists(AI_STUDIO_CONFIG):
        try:
            with open(AI_STUDIO_CONFIG) as f:
                cfg = json.load(f)
                return cfg.get("GOOGLE_API_KEY", "") or cfg.get("GEMINI_API_KEY", "")
        except Exception:
            pass
    return ""


def get_user_keys(token: Optional[str]) -> dict:
    """Return all API keys for a token from PostgreSQL."""
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT * FROM user_api_keys WHERE user_id = %s", (user["id"],))
        row = cur.fetchone()
        if not row:
            seed_g = _seed_legacy_google_key() if user["token"] == "default" else ""
            cur.execute(
                """
                INSERT INTO user_api_keys (user_id, google_ai_studio_key)
                VALUES (%s, %s)
                ON CONFLICT (user_id) DO NOTHING
                RETURNING *
                """,
                (user["id"], seed_g),
            )
            cur.execute("SELECT * FROM user_api_keys WHERE user_id = %s", (user["id"],))
            row = cur.fetchone()
    return _fmt_row(row) or {
        "google_ai_studio_key": "",
        "pixabay_api_key": "",
        "stock_api_key": "",
        "fal_api_key": "",
        "vertex_project_id": "",
    }


def save_user_keys(
    token: Optional[str],
    google_ai_studio_key: str = "",
    pixabay_api_key: str = "",
    stock_api_key: str = "",
    fal_api_key: str = "",
    vertex_project_id: Optional[str] = None,
) -> dict:
    """Persist non-empty API keys for the token in PostgreSQL."""
    cur_keys = get_user_keys(token)
    user = get_or_create_user(token)
    g_key = google_ai_studio_key.strip() or cur_keys.get("google_ai_studio_key", "")
    p_key = pixabay_api_key.strip() or cur_keys.get("pixabay_api_key", "")
    s_key = stock_api_key.strip() or cur_keys.get("stock_api_key", "")
    f_key = fal_api_key.strip() or cur_keys.get("fal_api_key", "")
    v_proj = vertex_project_id.strip() if vertex_project_id is not None else cur_keys.get("vertex_project_id", "")

    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO user_api_keys
                (user_id, google_ai_studio_key, pixabay_api_key, stock_api_key, fal_api_key, vertex_project_id, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (user_id) DO UPDATE SET
                google_ai_studio_key = EXCLUDED.google_ai_studio_key,
                pixabay_api_key = EXCLUDED.pixabay_api_key,
                stock_api_key = EXCLUDED.stock_api_key,
                fal_api_key = EXCLUDED.fal_api_key,
                vertex_project_id = EXCLUDED.vertex_project_id,
                updated_at = NOW()
            """,
            (user["id"], g_key, p_key, s_key, f_key, v_proj),
        )
    return get_user_keys(token)


def upsert_project_state(
    token: Optional[str],
    slug: str,
    title: str = "",
    status: str = "working_on",
    last_module: str = "",
    last_action: str = "",
    video_url: str = "",
    youtube_url: str = "",
    meta: Optional[dict] = None,
) -> dict:
    """Create or update a user's project state (next_to_work_on | working_on | qa_fixed | live)."""
    clean_slug = (slug or "").strip()
    if not clean_slug:
        return {}
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO project_states
                (user_id, slug, title, status, last_module, last_action, video_url, youtube_url, meta_json, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (user_id, slug) DO UPDATE SET
                title = COALESCE(NULLIF(EXCLUDED.title, ''), project_states.title),
                status = EXCLUDED.status,
                last_module = COALESCE(NULLIF(EXCLUDED.last_module, ''), project_states.last_module),
                last_action = COALESCE(NULLIF(EXCLUDED.last_action, ''), project_states.last_action),
                video_url = COALESCE(NULLIF(EXCLUDED.video_url, ''), project_states.video_url),
                youtube_url = COALESCE(NULLIF(EXCLUDED.youtube_url, ''), project_states.youtube_url),
                meta_json = project_states.meta_json || EXCLUDED.meta_json,
                updated_at = NOW()
            RETURNING *
            """,
            (
                user["id"],
                clean_slug,
                title.strip() or clean_slug.replace("_", " ").title(),
                status,
                last_module,
                last_action,
                video_url,
                youtube_url,
                Json(meta or {}),
            ),
        )
        row = cur.fetchone()
    return _fmt_row(row) or {}


def get_project_states(token: Optional[str], status: Optional[str] = None, limit: int = 30) -> list:
    """Return tracked project states ordered by most recently updated first."""
    user = get_or_create_user(token)
    lim = max(1, min(100, limit))
    with _connect() as conn, conn.cursor() as cur:
        if status:
            cur.execute(
                """
                SELECT id, slug, title, status, last_module, last_action, video_url, youtube_url, meta_json AS meta, updated_at
                FROM project_states
                WHERE user_id = %s AND status = %s
                ORDER BY updated_at DESC, id DESC LIMIT %s
                """,
                (user["id"], status, lim),
            )
        else:
            cur.execute(
                """
                SELECT id, slug, title, status, last_module, last_action, video_url, youtube_url, meta_json AS meta, updated_at
                FROM project_states
                WHERE user_id = %s
                ORDER BY updated_at DESC, id DESC LIMIT %s
                """,
                (user["id"], lim),
            )
        rows = cur.fetchall()
    return [_fmt_row(r) for r in rows]


def log_activity(
    token: Optional[str],
    module: str,
    action: str,
    topic_or_context: str = "",
    slug: str = "",
    payload: Optional[dict] = None,
) -> int:
    """Persist a user activity record into PostgreSQL."""
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO activities (user_id, module, action, topic_or_context, slug, payload_json)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (user["id"], module, action, topic_or_context, slug, Json(payload or {})),
        )
        row = cur.fetchone()
        return int(row["id"])


def get_activities(token: Optional[str], limit: int = 50, module: Optional[str] = None) -> list:
    """Fetch recent activities for the given token from PostgreSQL."""
    user = get_or_create_user(token)
    lim = max(1, min(200, limit))
    with _connect() as conn, conn.cursor() as cur:
        if module:
            cur.execute(
                """
                SELECT id, module, action, topic_or_context, slug, payload_json AS payload, created_at
                FROM activities
                WHERE user_id = %s AND module = %s
                ORDER BY id DESC LIMIT %s
                """,
                (user["id"], module, lim),
            )
        else:
            cur.execute(
                """
                SELECT id, module, action, topic_or_context, slug, payload_json AS payload, created_at
                FROM activities
                WHERE user_id = %s
                ORDER BY id DESC LIMIT %s
                """,
                (user["id"], lim),
            )
        rows = cur.fetchall()
    return [_fmt_row(r) for r in rows]


def get_activity_by_id(token: Optional[str], activity_id: int) -> Optional[dict]:
    """Fetch a single activity belonging to the token."""
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, module, action, topic_or_context, slug, payload_json AS payload, created_at
            FROM activities
            WHERE id = %s AND user_id = %s
            """,
            (activity_id, user["id"]),
        )
        row = cur.fetchone()
    return _fmt_row(row)
