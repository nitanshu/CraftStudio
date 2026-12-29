"""PostgreSQL database for token-based users, multi-provider API keys, project states, and activities."""
import json
import os
import threading
from datetime import datetime, timezone
from typing import Optional

_STEP_LOGGER = threading.local()


def set_step_logger(fn) -> None:
    """Attach a per-thread callback for streaming live background job step logs."""
    _STEP_LOGGER.fn = fn


def emit_step_log(msg: str) -> None:
    """Emit a live progress line to the active background job step, if any."""
    fn = getattr(_STEP_LOGGER, "fn", None)
    if fn:
        try:
            fn(str(msg))
        except Exception:
            pass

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
                youtube_client_id TEXT DEFAULT '',
                youtube_client_secret TEXT DEFAULT '',
                instagram_client_id TEXT DEFAULT '',
                instagram_client_secret TEXT DEFAULT '',
                local_first_mode BOOLEAN NOT NULL DEFAULT TRUE,
                enable_llm_cache BOOLEAN NOT NULL DEFAULT TRUE,
                ollama_base_url TEXT DEFAULT 'http://127.0.0.1:11434',
                ollama_model TEXT DEFAULT 'qwen2.5:7b',
                api_budget_cap_usd DOUBLE PRECISION NULL,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );

            ALTER TABLE user_api_keys ADD COLUMN IF NOT EXISTS youtube_client_id TEXT DEFAULT '';
            ALTER TABLE user_api_keys ADD COLUMN IF NOT EXISTS youtube_client_secret TEXT DEFAULT '';
            ALTER TABLE user_api_keys ADD COLUMN IF NOT EXISTS instagram_client_id TEXT DEFAULT '';
            ALTER TABLE user_api_keys ADD COLUMN IF NOT EXISTS instagram_client_secret TEXT DEFAULT '';
            ALTER TABLE user_api_keys ADD COLUMN IF NOT EXISTS local_first_mode BOOLEAN NOT NULL DEFAULT TRUE;
            ALTER TABLE user_api_keys ADD COLUMN IF NOT EXISTS enable_llm_cache BOOLEAN NOT NULL DEFAULT TRUE;
            ALTER TABLE user_api_keys ADD COLUMN IF NOT EXISTS ollama_base_url TEXT DEFAULT 'http://127.0.0.1:11434';
            ALTER TABLE user_api_keys ADD COLUMN IF NOT EXISTS ollama_model TEXT DEFAULT 'qwen2.5:7b';
            ALTER TABLE user_api_keys ADD COLUMN IF NOT EXISTS api_budget_cap_usd DOUBLE PRECISION NULL;

            CREATE TABLE IF NOT EXISTS llm_cache (
                cache_key TEXT PRIMARY KEY,
                response_text TEXT NOT NULL,
                provider TEXT DEFAULT '',
                saved_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );

            CREATE TABLE IF NOT EXISTS llm_usage_logs (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                provider TEXT NOT NULL,
                model TEXT DEFAULT '',
                input_tokens INTEGER NOT NULL DEFAULT 0,
                output_tokens INTEGER NOT NULL DEFAULT 0,
                estimated_cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0.0,
                cached BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );

            CREATE INDEX IF NOT EXISTS idx_llm_usage_user_created
                ON llm_usage_logs(user_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS social_connections (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                platform TEXT NOT NULL,
                account_name TEXT DEFAULT '',
                access_token TEXT DEFAULT '',
                refresh_token TEXT DEFAULT '',
                expires_at TIMESTAMPTZ NULL,
                stats_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE (user_id, platform)
            );

            CREATE TABLE IF NOT EXISTS oauth_states (
                state TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                platform TEXT NOT NULL,
                code_verifier TEXT DEFAULT '',
                redirect_uri TEXT DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );

            ALTER TABLE oauth_states ADD COLUMN IF NOT EXISTS code_verifier TEXT DEFAULT '';
            ALTER TABLE oauth_states ADD COLUMN IF NOT EXISTS redirect_uri TEXT DEFAULT '';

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
                creator_angle JSONB,
                ypp_gate_result JSONB,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE (user_id, slug)
            );

            ALTER TABLE project_states ADD COLUMN IF NOT EXISTS creator_angle JSONB;
            ALTER TABLE project_states ADD COLUMN IF NOT EXISTS ypp_gate_result JSONB;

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

            CREATE TABLE IF NOT EXISTS automation_jobs (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                slug TEXT DEFAULT '',
                topic TEXT NOT NULL,
                angle TEXT DEFAULT '',
                target_minutes INTEGER NOT NULL DEFAULT 2,
                platform TEXT NOT NULL DEFAULT 'both',
                visual_mode TEXT NOT NULL DEFAULT 'hyperframes',
                voice TEXT NOT NULL DEFAULT 'en-US-AndrewNeural',
                status TEXT NOT NULL DEFAULT 'queued',
                current_step TEXT DEFAULT 'script',
                failed_step TEXT DEFAULT '',
                error_message TEXT DEFAULT '',
                steps_json JSONB NOT NULL DEFAULT '[]'::jsonb,
                result_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );

            CREATE INDEX IF NOT EXISTS idx_automation_jobs_user_created
                ON automation_jobs(user_id, id DESC);

            CREATE TABLE IF NOT EXISTS channel_projects (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                slug TEXT NOT NULL,
                name TEXT NOT NULL,
                niche TEXT DEFAULT '',
                description TEXT DEFAULT '',
                defaults_json JSONB NOT NULL DEFAULT '{}'::jsonb,
                video_slugs_json JSONB NOT NULL DEFAULT '[]'::jsonb,
                is_active BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE (user_id, slug)
            );

            CREATE INDEX IF NOT EXISTS idx_channel_projects_user_updated
                ON channel_projects(user_id, is_active DESC, updated_at DESC, id DESC);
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
        "youtube_client_id": "",
        "youtube_client_secret": "",
        "instagram_client_id": "",
        "instagram_client_secret": "",
        "local_first_mode": True,
        "enable_llm_cache": True,
        "ollama_base_url": "http://127.0.0.1:11434",
        "ollama_model": "qwen2.5:7b",
        "api_budget_cap_usd": None,
    }


def save_user_keys(
    token: Optional[str],
    google_ai_studio_key: str = "",
    pixabay_api_key: str = "",
    stock_api_key: str = "",
    fal_api_key: str = "",
    vertex_project_id: Optional[str] = None,
    youtube_client_id: str = "",
    youtube_client_secret: str = "",
    instagram_client_id: str = "",
    instagram_client_secret: str = "",
    local_first_mode: Optional[bool] = None,
    enable_llm_cache: Optional[bool] = None,
    ollama_base_url: Optional[str] = None,
    ollama_model: Optional[str] = None,
    api_budget_cap_usd: Optional[float] = None,
    clear_budget_cap: bool = False,
) -> dict:
    """Persist non-empty API & OAuth keys and Local-First controls for the token in PostgreSQL."""
    cur_keys = get_user_keys(token)
    user = get_or_create_user(token)
    g_key = google_ai_studio_key.strip() or cur_keys.get("google_ai_studio_key", "")
    p_key = pixabay_api_key.strip() or cur_keys.get("pixabay_api_key", "")
    s_key = stock_api_key.strip() or cur_keys.get("stock_api_key", "")
    f_key = fal_api_key.strip() or cur_keys.get("fal_api_key", "")
    v_proj = vertex_project_id.strip() if vertex_project_id is not None else cur_keys.get("vertex_project_id", "")
    yt_cid = youtube_client_id.strip() or cur_keys.get("youtube_client_id", "")
    yt_csec = youtube_client_secret.strip() or cur_keys.get("youtube_client_secret", "")
    ig_cid = instagram_client_id.strip() or cur_keys.get("instagram_client_id", "")
    ig_csec = instagram_client_secret.strip() or cur_keys.get("instagram_client_secret", "")

    lf_mode = bool(cur_keys.get("local_first_mode", True)) if local_first_mode is None else bool(local_first_mode)
    cache_on = bool(cur_keys.get("enable_llm_cache", True)) if enable_llm_cache is None else bool(enable_llm_cache)
    ol_url = (ollama_base_url.strip() if ollama_base_url is not None else (cur_keys.get("ollama_base_url") or "")).rstrip("/") or "http://127.0.0.1:11434"
    ol_model = (ollama_model.strip() if ollama_model is not None else (cur_keys.get("ollama_model") or "")) or "qwen2.5:7b"
    if clear_budget_cap:
        budget_cap = None
    elif api_budget_cap_usd is not None:
        budget_cap = max(0.0, float(api_budget_cap_usd))
    else:
        budget_cap = cur_keys.get("api_budget_cap_usd")

    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO user_api_keys
                (user_id, google_ai_studio_key, pixabay_api_key, stock_api_key, fal_api_key, vertex_project_id,
                 youtube_client_id, youtube_client_secret, instagram_client_id, instagram_client_secret,
                 local_first_mode, enable_llm_cache, ollama_base_url, ollama_model, api_budget_cap_usd, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (user_id) DO UPDATE SET
                google_ai_studio_key = EXCLUDED.google_ai_studio_key,
                pixabay_api_key = EXCLUDED.pixabay_api_key,
                stock_api_key = EXCLUDED.stock_api_key,
                fal_api_key = EXCLUDED.fal_api_key,
                vertex_project_id = EXCLUDED.vertex_project_id,
                youtube_client_id = EXCLUDED.youtube_client_id,
                youtube_client_secret = EXCLUDED.youtube_client_secret,
                instagram_client_id = EXCLUDED.instagram_client_id,
                instagram_client_secret = EXCLUDED.instagram_client_secret,
                local_first_mode = EXCLUDED.local_first_mode,
                enable_llm_cache = EXCLUDED.enable_llm_cache,
                ollama_base_url = EXCLUDED.ollama_base_url,
                ollama_model = EXCLUDED.ollama_model,
                api_budget_cap_usd = EXCLUDED.api_budget_cap_usd,
                updated_at = NOW()
            """,
            (
                user["id"], g_key, p_key, s_key, f_key, v_proj,
                yt_cid, yt_csec, ig_cid, ig_csec,
                lf_mode, cache_on, ol_url, ol_model, budget_cap,
            ),
        )
    return get_user_keys(token)


def save_oauth_state(
    token: Optional[str],
    state: str,
    platform: str,
    code_verifier: str = "",
    redirect_uri: str = "",
) -> None:
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM oauth_states WHERE created_at < NOW() - INTERVAL '30 minutes'")
        cur.execute(
            "INSERT INTO oauth_states (state, user_id, platform, code_verifier, redirect_uri) VALUES (%s, %s, %s, %s, %s)",
            (state, user["id"], platform, code_verifier or "", redirect_uri or ""),
        )


def consume_oauth_state(state: str, platform: str) -> Optional[dict]:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            DELETE FROM oauth_states
            WHERE state = %s AND platform = %s AND created_at > NOW() - INTERVAL '30 minutes'
            RETURNING user_id, platform, code_verifier, redirect_uri
            """,
            (state, platform),
        )
        row = cur.fetchone()
        if not row:
            return None
        cur.execute("SELECT id, token, display_name FROM users WHERE id = %s", (row["user_id"],))
        user_row = _fmt_row(cur.fetchone()) or {}
        user_row["code_verifier"] = row.get("code_verifier") or ""
        user_row["redirect_uri"] = row.get("redirect_uri") or ""
        return user_row


def upsert_social_connection(
    token: Optional[str],
    platform: str,
    account_name: str = "",
    access_token: str = "",
    refresh_token: str = "",
    expires_at: Optional[datetime] = None,
    stats: Optional[dict] = None,
) -> dict:
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO social_connections
                (user_id, platform, account_name, access_token, refresh_token, expires_at, stats_json, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (user_id, platform) DO UPDATE SET
                account_name = COALESCE(NULLIF(EXCLUDED.account_name, ''), social_connections.account_name),
                access_token = COALESCE(NULLIF(EXCLUDED.access_token, ''), social_connections.access_token),
                refresh_token = COALESCE(NULLIF(EXCLUDED.refresh_token, ''), social_connections.refresh_token),
                expires_at = COALESCE(EXCLUDED.expires_at, social_connections.expires_at),
                stats_json = EXCLUDED.stats_json,
                updated_at = NOW()
            RETURNING id, platform, account_name, stats_json AS stats, updated_at
            """,
            (user["id"], platform, account_name, access_token, refresh_token, expires_at, Json(stats or {})),
        )
        return _fmt_row(cur.fetchone()) or {}


def get_social_connections(token: Optional[str], include_secrets: bool = False) -> dict:
    user = get_or_create_user(token)
    cols = "platform, account_name, stats_json AS stats, updated_at"
    if include_secrets:
        cols = "platform, account_name, access_token, refresh_token, expires_at, stats_json AS stats, updated_at"
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(f"SELECT {cols} FROM social_connections WHERE user_id = %s", (user["id"],))
        rows = cur.fetchall()
    return {r["platform"]: _fmt_row(r) for r in rows}


def delete_social_connection(token: Optional[str], platform: str) -> None:
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM social_connections WHERE user_id = %s AND platform = %s", (user["id"], platform))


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
    creator_angle: Optional[dict] = None,
    ypp_gate_result: Optional[dict] = None,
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
                (user_id, slug, title, status, last_module, last_action, video_url, youtube_url, meta_json, creator_angle, ypp_gate_result, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (user_id, slug) DO UPDATE SET
                title = COALESCE(NULLIF(EXCLUDED.title, ''), project_states.title),
                status = EXCLUDED.status,
                last_module = COALESCE(NULLIF(EXCLUDED.last_module, ''), project_states.last_module),
                last_action = COALESCE(NULLIF(EXCLUDED.last_action, ''), project_states.last_action),
                video_url = COALESCE(NULLIF(EXCLUDED.video_url, ''), project_states.video_url),
                youtube_url = COALESCE(NULLIF(EXCLUDED.youtube_url, ''), project_states.youtube_url),
                meta_json = project_states.meta_json || EXCLUDED.meta_json,
                creator_angle = COALESCE(EXCLUDED.creator_angle, project_states.creator_angle),
                ypp_gate_result = COALESCE(EXCLUDED.ypp_gate_result, project_states.ypp_gate_result),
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
                Json(creator_angle) if creator_angle is not None else None,
                Json(ypp_gate_result) if ypp_gate_result is not None else None,
            ),
        )
        row = cur.fetchone()
    return _fmt_row(row) or {}


def save_creator_angle(token: Optional[str], slug: str, creator_angle: Optional[dict], title: str = "") -> dict:
    """Persist CreatorAngle JSONB onto project_states for a given user/slug."""
    clean_slug = (slug or "").strip()
    if not clean_slug:
        return {}
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO project_states (user_id, slug, title, status, last_module, last_action, creator_angle, updated_at)
            VALUES (%s, %s, %s, 'working_on', 'creator_angle', 'creator_angle_saved', %s, NOW())
            ON CONFLICT (user_id, slug) DO UPDATE SET
                title = COALESCE(NULLIF(EXCLUDED.title, ''), project_states.title),
                creator_angle = EXCLUDED.creator_angle,
                updated_at = NOW()
            RETURNING *
            """,
            (user["id"], clean_slug, title.strip() or clean_slug.replace("_", " ").title(), Json(creator_angle or {})),
        )
        row = cur.fetchone()
    return _fmt_row(row) or {}


def get_creator_angle(token: Optional[str], slug: str) -> Optional[dict]:
    """Fetch persisted CreatorAngle JSONB from project_states for a user/slug."""
    clean_slug = (slug or "").strip()
    if not clean_slug:
        return None
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT creator_angle FROM project_states WHERE user_id = %s AND slug = %s",
            (user["id"], clean_slug),
        )
        row = cur.fetchone()
    if row and isinstance(row.get("creator_angle"), dict):
        return dict(row["creator_angle"])
    return None


def save_ypp_gate_result(token: Optional[str], slug: str, ypp_gate_result: Optional[dict], title: str = "") -> dict:
    """Persist YppGateResult JSONB onto project_states for a user/slug."""
    clean_slug = (slug or "").strip()
    if not clean_slug:
        return {}
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO project_states (user_id, slug, title, status, last_module, last_action, ypp_gate_result, updated_at)
            VALUES (%s, %s, %s, 'working_on', 'module7_qa', 'ypp_gate', %s, NOW())
            ON CONFLICT (user_id, slug) DO UPDATE SET
                title = COALESCE(NULLIF(EXCLUDED.title, ''), project_states.title),
                ypp_gate_result = EXCLUDED.ypp_gate_result,
                updated_at = NOW()
            RETURNING *
            """,
            (user["id"], clean_slug, title.strip() or clean_slug.replace("_", " ").title(), Json(ypp_gate_result or {})),
        )
        row = cur.fetchone()
    return _fmt_row(row) or {}


def get_ypp_gate_result(token: Optional[str], slug: str) -> Optional[dict]:
    """Fetch persisted YppGateResult JSONB from project_states for a user/slug."""
    clean_slug = (slug or "").strip()
    if not clean_slug:
        return None
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT ypp_gate_result FROM project_states WHERE user_id = %s AND slug = %s",
            (user["id"], clean_slug),
        )
        row = cur.fetchone()
    if row and isinstance(row.get("ypp_gate_result"), dict):
        return dict(row["ypp_gate_result"])
    return None


def get_recent_scripts(token: Optional[str], limit: int = 30, exclude_slug: str = "") -> list:
    """Fetch up to the last N distinct generated script payloads for self-similarity & format-rotation checks."""
    user = get_or_create_user(token)
    lim = max(1, min(50, int(limit or 30)))
    ex = (exclude_slug or "").strip()
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT slug, topic_or_context, payload_json, created_at
            FROM activities
            WHERE user_id = %s AND module = 'module3_script' AND action = 'generate_script'
            ORDER BY id DESC LIMIT %s
            """,
            (user["id"], lim * 2),
        )
        rows = cur.fetchall()
    out = []
    seen_slugs: set[str] = set()
    for row in rows:
        rslug = str(row.get("slug") or "").strip()
        if ex and rslug == ex:
            continue
        if rslug and rslug in seen_slugs:
            continue
        if rslug:
            seen_slugs.add(rslug)
        payload = row.get("payload_json") or {}
        scenes = payload.get("scenes") or []
        narrations = [str(s.get("narration") or "").strip() for s in scenes if str(s.get("narration") or "").strip()]
        script_text = "\n\n".join(narrations)
        if not script_text:
            continue
        out.append({
            "slug": rslug,
            "topic": str(payload.get("topic") or row.get("topic_or_context") or rslug),
            "script_text": script_text,
            "beat_1": narrations[0] if narrations else "",
            "beat_roles": [str(s.get("beat_role") or "") for s in scenes],
            "created_at": _fmt_row({"c": row.get("created_at")})["c"] if row.get("created_at") else "",
        })
        if len(out) >= lim:
            break
    return out


def get_project_states(token: Optional[str], status: Optional[str] = None, limit: int = 30) -> list:
    """Return tracked project states ordered by most recently updated first."""
    user = get_or_create_user(token)
    lim = max(1, min(100, limit))
    with _connect() as conn, conn.cursor() as cur:
        if status:
            cur.execute(
                """
                SELECT id, slug, title, status, last_module, last_action, video_url, youtube_url,
                       meta_json AS meta, creator_angle, ypp_gate_result, updated_at
                FROM project_states
                WHERE user_id = %s AND status = %s
                ORDER BY updated_at DESC, id DESC LIMIT %s
                """,
                (user["id"], status, lim),
            )
        else:
            cur.execute(
                """
                SELECT id, slug, title, status, last_module, last_action, video_url, youtube_url,
                       meta_json AS meta, creator_angle, ypp_gate_result, updated_at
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


def check_db_connection() -> bool:
    """Verify PostgreSQL connectivity for Engine Health Diagnostics."""
    try:
        with _connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
        return True
    except Exception:
        return False


def get_cached_llm_response(cache_key: str, ttl_hours: int = 24) -> Optional[str]:
    """Return cached LLM response if fresh within ttl_hours."""
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT response_text FROM llm_cache
            WHERE cache_key = %s AND created_at > NOW() - (%s || ' hours')::interval
            """,
            (cache_key, int(ttl_hours)),
        )
        row = cur.fetchone()
    return str(row["response_text"]) if row else None


def set_cached_llm_response(cache_key: str, response_text: str, provider: str = "", saved_usd: float = 0.0) -> None:
    """Persist LLM response in PostgreSQL cache for zero-cost repeat hits."""
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO llm_cache (cache_key, response_text, provider, saved_usd, created_at)
            VALUES (%s, %s, %s, %s, NOW())
            ON CONFLICT (cache_key) DO UPDATE SET
                response_text = EXCLUDED.response_text,
                provider = EXCLUDED.provider,
                saved_usd = EXCLUDED.saved_usd,
                created_at = NOW()
            """,
            (cache_key, response_text, provider, float(saved_usd)),
        )


def record_llm_usage(
    token: Optional[str],
    provider: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    estimated_cost_usd: float,
    cached: bool = False,
) -> None:
    """Log an LLM call (or cache hit) for Credit Guard budgeting and telemetry."""
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO llm_usage_logs
                (user_id, provider, model, input_tokens, output_tokens, estimated_cost_usd, cached)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (user["id"], provider, model, int(input_tokens), int(output_tokens), float(estimated_cost_usd), bool(cached)),
        )


def get_llm_usage_summary(token: Optional[str]) -> dict:
    """Return per-user LLM spend, call count, and cache savings."""
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                COUNT(*) AS total_calls,
                COUNT(*) FILTER (WHERE cached) AS cache_hits,
                COALESCE(SUM(CASE WHEN NOT cached AND provider NOT IN ('ollama', 'cache') THEN estimated_cost_usd ELSE 0 END), 0.0) AS total_cost_usd,
                COALESCE(SUM(CASE WHEN cached OR provider = 'ollama' THEN estimated_cost_usd ELSE 0 END), 0.0) AS estimated_savings_usd
            FROM llm_usage_logs
            WHERE user_id = %s
            """,
            (user["id"],),
        )
        row = cur.fetchone() or {}
    return {
        "total_calls": int(row.get("total_calls") or 0),
        "cache_hits": int(row.get("cache_hits") or 0),
        "total_cost_usd": round(float(row.get("total_cost_usd") or 0.0), 6),
        "estimated_savings_usd": round(float(row.get("estimated_savings_usd") or 0.0), 6),
    }


def create_automation_job(
    token: Optional[str],
    topic: str,
    angle: str = "",
    target_minutes: int = 2,
    platform: str = "both",
    visual_mode: str = "hyperframes",
    voice: str = "en-US-AndrewNeural",
    steps: Optional[list] = None,
) -> dict:
    """Create a background automation job row in PostgreSQL."""
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO automation_jobs
                (user_id, topic, angle, target_minutes, platform, visual_mode, voice, status, current_step, steps_json)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'queued', 'script', %s)
            RETURNING id, slug, topic, angle, target_minutes, platform, visual_mode, voice,
                      status, current_step, failed_step, error_message,
                      steps_json AS steps, result_json AS result, created_at, updated_at
            """,
            (user["id"], topic, angle, target_minutes, platform, visual_mode, voice, Json(steps or [])),
        )
        row = cur.fetchone()
    return _fmt_row(row) or {}


def update_automation_job(
    job_id: int,
    slug: Optional[str] = None,
    status: Optional[str] = None,
    current_step: Optional[str] = None,
    failed_step: Optional[str] = None,
    error_message: Optional[str] = None,
    steps: Optional[list] = None,
    result: Optional[dict] = None,
) -> Optional[dict]:
    """Update step status, errors, or output URLs of an automation job."""
    sets = ["updated_at = NOW()"]
    vals = []
    if slug is not None:
        sets.append("slug = %s"); vals.append(slug)
    if status is not None:
        sets.append("status = %s"); vals.append(status)
    if current_step is not None:
        sets.append("current_step = %s"); vals.append(current_step)
    if failed_step is not None:
        sets.append("failed_step = %s"); vals.append(failed_step)
    if error_message is not None:
        sets.append("error_message = %s"); vals.append(error_message)
    if steps is not None:
        sets.append("steps_json = %s"); vals.append(Json(steps))
    if result is not None:
        sets.append("result_json = %s"); vals.append(Json(result))
    vals.append(job_id)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            UPDATE automation_jobs SET {", ".join(sets)}
            WHERE id = %s
            RETURNING id, slug, topic, angle, target_minutes, platform, visual_mode, voice,
                      status, current_step, failed_step, error_message,
                      steps_json AS steps, result_json AS result, created_at, updated_at
            """,
            tuple(vals),
        )
        row = cur.fetchone()
    return _fmt_row(row)


def list_automation_jobs(token: Optional[str], limit: int = 30) -> list:
    """Return automation pipeline runs for this token, newest first."""
    user = get_or_create_user(token)
    lim = max(1, min(100, limit))
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, slug, topic, angle, target_minutes, platform, visual_mode, voice,
                   status, current_step, failed_step, error_message,
                   steps_json AS steps, result_json AS result, created_at, updated_at
            FROM automation_jobs
            WHERE user_id = %s
            ORDER BY id DESC LIMIT %s
            """,
            (user["id"], lim),
        )
        rows = cur.fetchall()
    return [_fmt_row(r) for r in rows]


def get_automation_job(token: Optional[str], job_id: int) -> Optional[dict]:
    """Fetch a single automation job belonging to this token."""
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, slug, topic, angle, target_minutes, platform, visual_mode, voice,
                   status, current_step, failed_step, error_message,
                   steps_json AS steps, result_json AS result, created_at, updated_at
            FROM automation_jobs
            WHERE id = %s AND user_id = %s
            """,
            (job_id, user["id"]),
        )
        row = cur.fetchone()
    return _fmt_row(row)


def recover_project_plan(slug: str, token: Optional[str], projects_dir: str) -> Optional[dict]:
    """Load plan.json from disk, or recover & materialize it from PostgreSQL script activities if missing."""
    clean_slug = (slug or "").strip()
    if not clean_slug:
        return None
    pdir = os.path.join(projects_dir, clean_slug)
    plan_path = os.path.join(pdir, "plan.json")
    if os.path.exists(plan_path):
        try:
            with open(plan_path) as f:
                data = json.load(f)
            if isinstance(data, dict) and data.get("scenes"):
                return data
        except Exception:
            pass

    user = get_or_create_user(token)
    recovered = None
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT payload_json FROM activities
            WHERE slug = %s AND module = 'module3_script'
            ORDER BY (user_id = %s) DESC, id DESC LIMIT 1
            """,
            (clean_slug, user["id"]),
        )
        row = cur.fetchone()
        if row and isinstance(row.get("payload_json"), dict) and row["payload_json"].get("scenes"):
            recovered = dict(row["payload_json"])
    if not recovered:
        return None

    recovered["slug"] = clean_slug
    os.makedirs(os.path.join(pdir, "clips"), exist_ok=True)
    with open(plan_path, "w") as f:
        json.dump(recovered, f, indent=2)
    return recovered


def delete_project_data(token: Optional[str], slug: str) -> dict:
    """Delete token-scoped DB rows (project_states, activities, automation_jobs) for a discarded project slug."""
    user = get_or_create_user(token)
    clean_slug = (slug or "").strip()
    if not clean_slug:
        return {"project_states": 0, "activities": 0, "automation_jobs": 0}
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM project_states WHERE user_id = %s AND slug = %s", (user["id"], clean_slug))
        ps_cnt = cur.rowcount
        cur.execute(
            "DELETE FROM activities WHERE user_id = %s AND (slug = %s OR COALESCE(payload_json->>'slug', '') = %s)",
            (user["id"], clean_slug, clean_slug),
        )
        act_cnt = cur.rowcount
        cur.execute(
            "DELETE FROM automation_jobs WHERE user_id = %s AND (slug = %s OR COALESCE(result_json->>'slug', '') = %s)",
            (user["id"], clean_slug, clean_slug),
        )
        job_cnt = cur.rowcount
        cur.execute(
            """
            SELECT id, video_slugs_json FROM channel_projects
            WHERE user_id = %s
            """,
            (user["id"],),
        )
        for cprow in cur.fetchall() or []:
            items = list(cprow.get("video_slugs_json") or [])
            kept = [it for it in items if (it.get("slug") if isinstance(it, dict) else str(it)) != clean_slug]
            if len(kept) != len(items):
                cur.execute(
                    "UPDATE channel_projects SET video_slugs_json = %s, updated_at = NOW() WHERE id = %s",
                    (Json(kept), cprow["id"]),
                )
    return {"project_states": ps_cnt, "activities": act_cnt, "automation_jobs": job_cnt}


def _default_project_settings_for_niche(niche: str) -> dict:
    blob = (niche or "").lower()
    if any(k in blob for k in ("kid", "math", "study", "school", "abcd", "phonics", "child")):
        return {
            "template_id": "kids_learning_math_abc",
            "engine": "hyperframes",
            "aspect_ratio": "16:9",
            "camera_fov": "Storybook Classroom Wide (16:9)",
            "default_hook": "Playful step-by-step visual story with counting & interactive examples",
            "story_mode": "kids_learning",
            "voice": "en-US-AriaNeural",
            "target_minutes": 2,
        }
    if any(k in blob for k in ("reel", "pixar", "cartoon", "story", "animation", "short")):
        return {
            "template_id": "animated_character_reel",
            "engine": "fal_ai",
            "aspect_ratio": "9:16",
            "camera_fov": "Follow Cam 50mm Portrait (9:16)",
            "default_hook": "Expressive 5-second animated character beats with music bed",
            "story_mode": "animated_reel",
            "voice": "en-US-AriaNeural",
            "target_minutes": 1,
        }
    return {
        "template_id": "obsidian_technical_blueprint",
        "engine": "hyperframes",
        "aspect_ratio": "16:9",
        "camera_fov": "Static Wide Stage + Synchronized Card Reveals (16:9)",
        "default_hook": "Visual first-principles architecture breakdown with concrete examples",
        "story_mode": "tech",
        "voice": "en-US-AndrewNeural",
        "target_minutes": 2,
    }


def list_channel_projects(token: Optional[str]) -> list:
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, slug, name, niche, description,
                   defaults_json AS defaults, video_slugs_json AS video_items,
                   is_active, created_at, updated_at
            FROM channel_projects
            WHERE user_id = %s
            ORDER BY is_active DESC, updated_at DESC, id DESC
            """,
            (user["id"],),
        )
        rows = cur.fetchall() or []
    return [_fmt_row(r) for r in rows]


def get_channel_project(token: Optional[str], project_id: int) -> Optional[dict]:
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, slug, name, niche, description,
                   defaults_json AS defaults, video_slugs_json AS video_items,
                   is_active, created_at, updated_at
            FROM channel_projects
            WHERE id = %s AND user_id = %s
            """,
            (project_id, user["id"]),
        )
        row = cur.fetchone()
    return _fmt_row(row)


def create_channel_project(
    token: Optional[str],
    name: str,
    niche: str = "",
    description: str = "",
    defaults: Optional[dict] = None,
) -> dict:
    from core.config import slugify

    user = get_or_create_user(token)
    clean_name = (name or "").strip() or "Untitled Series"
    clean_niche = (niche or "").strip() or "General"
    base_slug = slugify(clean_name)
    merged_defaults = _default_project_settings_for_niche(clean_niche)
    if isinstance(defaults, dict):
        merged_defaults.update({k: v for k, v in defaults.items() if v not in (None, "")})

    with _connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE channel_projects SET is_active = FALSE WHERE user_id = %s", (user["id"],))
        cand_slug = base_slug
        cur.execute("SELECT 1 FROM channel_projects WHERE user_id = %s AND slug = %s", (user["id"], cand_slug))
        if cur.fetchone():
            cand_slug = f"{base_slug}_{int(datetime.now().timestamp()) % 100000}"
        cur.execute(
            """
            INSERT INTO channel_projects
                (user_id, slug, name, niche, description, defaults_json, video_slugs_json, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
            RETURNING id, slug, name, niche, description,
                      defaults_json AS defaults, video_slugs_json AS video_items,
                      is_active, created_at, updated_at
            """,
            (user["id"], cand_slug, clean_name, clean_niche, description.strip(), Json(merged_defaults), Json([])),
        )
        row = cur.fetchone()
    return _fmt_row(row) or {}


def update_channel_project(
    token: Optional[str],
    project_id: int,
    name: Optional[str] = None,
    niche: Optional[str] = None,
    description: Optional[str] = None,
    defaults: Optional[dict] = None,
    video_items: Optional[list] = None,
    is_active: Optional[bool] = None,
) -> Optional[dict]:
    user = get_or_create_user(token)
    existing = get_channel_project(token, project_id)
    if not existing:
        return None
    sets = ["updated_at = NOW()"]
    vals = []
    if name is not None and name.strip():
        sets.append("name = %s"); vals.append(name.strip())
    if niche is not None:
        sets.append("niche = %s"); vals.append(niche.strip())
    if description is not None:
        sets.append("description = %s"); vals.append(description.strip())
    if defaults is not None:
        merged = dict(existing.get("defaults") or {})
        merged.update(defaults)
        sets.append("defaults_json = %s"); vals.append(Json(merged))
    if video_items is not None:
        sets.append("video_slugs_json = %s"); vals.append(Json(video_items))
    with _connect() as conn, conn.cursor() as cur:
        if is_active is True:
            cur.execute("UPDATE channel_projects SET is_active = FALSE WHERE user_id = %s", (user["id"],))
            sets.append("is_active = TRUE")
        elif is_active is False:
            sets.append("is_active = FALSE")
        vals.extend([project_id, user["id"]])
        cur.execute(
            f"""
            UPDATE channel_projects SET {", ".join(sets)}
            WHERE id = %s AND user_id = %s
            RETURNING id, slug, name, niche, description,
                      defaults_json AS defaults, video_slugs_json AS video_items,
                      is_active, created_at, updated_at
            """,
            tuple(vals),
        )
        row = cur.fetchone()
    return _fmt_row(row)


def link_video_to_channel_project(
    token: Optional[str],
    project_id: Optional[int],
    video_slug: str,
    title: str = "",
    video_url: str = "",
    engine: str = "",
    settings: Optional[dict] = None,
) -> Optional[dict]:
    clean_slug = (video_slug or "").strip()
    if not clean_slug or not project_id:
        return None
    proj = get_channel_project(token, int(project_id))
    if not proj:
        return None
    items = list(proj.get("video_items") or [])
    idx = next((i for i, it in enumerate(items) if (it.get("slug") if isinstance(it, dict) else it) == clean_slug), None)
    clean_settings = {k: v for k, v in (settings or {}).items() if v not in (None, "")}
    entry = {
        "slug": clean_slug,
        "title": title.strip() or clean_slug.replace("_", " ").title(),
        "video_url": video_url or "",
        "engine": engine or "",
        "added_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if idx is not None:
        old = dict(items[idx]) if isinstance(items[idx], dict) else {"slug": clean_slug}
        merged_settings = dict(old.get("settings") or {})
        merged_settings.update(clean_settings)
        old.update({k: v for k, v in entry.items() if v})
        if merged_settings:
            old["settings"] = merged_settings
        items[idx] = old
    else:
        if clean_settings:
            entry["settings"] = clean_settings
        items.append(entry)
    return update_channel_project(token, int(project_id), video_items=items)


def delete_channel_project(token: Optional[str], project_id: int) -> bool:
    user = get_or_create_user(token)
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM channel_projects WHERE id = %s AND user_id = %s", (project_id, user["id"]))
        return cur.rowcount > 0
