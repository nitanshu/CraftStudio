"""YouTube & Instagram OAuth Connections + Live Channel Stats (Views, Subscribers, Comments)."""
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

import requests
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from core.db import (
    consume_oauth_state,
    delete_social_connection,
    get_social_connections,
    get_user_keys,
    log_activity,
    save_oauth_state,
    upsert_social_connection,
)

router = APIRouter(tags=["social"])


class DisconnectReq(BaseModel):
    platform: str


def _resolve_oauth_creds(token: Optional[str]) -> dict:
    keys = get_user_keys(token)
    return {
        "youtube_client_id": keys.get("youtube_client_id") or os.getenv("YOUTUBE_CLIENT_ID", ""),
        "youtube_client_secret": keys.get("youtube_client_secret") or os.getenv("YOUTUBE_CLIENT_SECRET", ""),
        "instagram_client_id": keys.get("instagram_client_id") or os.getenv("INSTAGRAM_CLIENT_ID", ""),
        "instagram_client_secret": keys.get("instagram_client_secret") or os.getenv("INSTAGRAM_CLIENT_SECRET", ""),
    }


def _parse_iso_duration_sec(iso_dur: str) -> int:
    import re
    m = re.match(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", (iso_dur or "").strip())
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)


def _fetch_youtube_stats(access_token: str) -> tuple[str, dict]:
    resp = requests.get(
        "https://www.googleapis.com/youtube/v3/channels",
        params={"part": "snippet,statistics,contentDetails", "mine": "true"},
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=15,
    )
    resp.raise_for_status()
    items = resp.json().get("items") or []
    if not items:
        return "YouTube Channel", {
            "views": 0,
            "subscribers": 0,
            "total_videos": 0,
            "channel_handle": "",
            "avatar_url": "",
            "recent_videos": [],
        }
    ch = items[0]
    snip = ch.get("snippet") or {}
    title = snip.get("title") or "YouTube Channel"
    handle = snip.get("customUrl") or ""
    thumbs = snip.get("thumbnails") or {}
    avatar = (thumbs.get("default") or thumbs.get("medium") or {}).get("url", "")
    st = ch.get("statistics") or {}
    uploads_pl = ((ch.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads", "")

    recent_videos = []
    if uploads_pl:
        try:
            pl_r = requests.get(
                "https://www.googleapis.com/youtube/v3/playlistItems",
                params={"part": "contentDetails", "playlistId": uploads_pl, "maxResults": 25},
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=15,
            )
            if pl_r.ok:
                vid_ids = [
                    (it.get("contentDetails") or {}).get("videoId")
                    for it in (pl_r.json().get("items") or [])
                    if (it.get("contentDetails") or {}).get("videoId")
                ]
                if vid_ids:
                    v_r = requests.get(
                        "https://www.googleapis.com/youtube/v3/videos",
                        params={"part": "snippet,statistics,contentDetails", "id": ",".join(vid_ids[:25])},
                        headers={"Authorization": f"Bearer {access_token}"},
                        timeout=15,
                    )
                    if v_r.ok:
                        for v in (v_r.json().get("items") or []):
                            vs = v.get("snippet") or {}
                            vst = v.get("statistics") or {}
                            vcd = v.get("contentDetails") or {}
                            vt = vs.get("thumbnails") or {}
                            thumb = (
                                (vt.get("high") or vt.get("medium") or vt.get("default") or {}).get("url", "")
                            )
                            vid = v.get("id", "")
                            dur_s = _parse_iso_duration_sec(vcd.get("duration") or "")
                            title_txt = vs.get("title") or "Untitled Video"
                            desc_txt = vs.get("description") or ""
                            is_short = "#shorts" in title_txt.lower() or "#shorts" in desc_txt.lower() or (0 < dur_s <= 60)
                            recent_videos.append({
                                "id": vid,
                                "title": title_txt,
                                "thumbnail": thumb,
                                "duration_seconds": dur_s,
                                "aspect_ratio": "9:16" if is_short else "16:9",
                                "published_at": (vs.get("publishedAt") or "")[:10],
                                "published_at_full": vs.get("publishedAt") or "",
                                "views": int(vst.get("viewCount") or 0),
                                "likes": int(vst.get("likeCount") or 0),
                                "comments": int(vst.get("commentCount") or 0),
                                "url": f"https://www.youtube.com/watch?v={vid}",
                            })
                        recent_videos.sort(
                            key=lambda rv: rv.get("published_at_full") or rv.get("published_at") or "",
                            reverse=True,
                        )
        except Exception:
            pass

    return title, {
        "views": int(st.get("viewCount") or 0),
        "subscribers": int(st.get("subscriberCount") or 0),
        "total_videos": int(st.get("videoCount") or 0),
        "channel_handle": handle,
        "avatar_url": avatar,
        "recent_videos": recent_videos,
    }


def _refresh_google_access_token_detailed(
    refresh_token: str, client_id: str, client_secret: str
) -> tuple[Optional[str], Optional[datetime], str]:
    if not (refresh_token and client_id and client_secret):
        return None, None, "missing_credentials"
    try:
        r = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=15,
        )
    except Exception as exc:
        return None, None, str(exc)
    if r.ok:
        data = r.json() or {}
        access_token = data.get("access_token")
        expires_at = None
        expires_in = data.get("expires_in")
        if expires_in is not None:
            try:
                expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
            except (TypeError, ValueError):
                expires_at = None
        if access_token:
            return access_token, expires_at, ""
        return None, None, "missing_access_token"
    try:
        err_data = r.json() or {}
        err_msg = err_data.get("error_description") or err_data.get("error") or r.text[:200]
        if err_data.get("error") and err_data.get("error_description"):
            err_msg = f"{err_data['error']}: {err_data['error_description']}"
    except Exception:
        err_msg = r.text[:200]
    return None, None, str(err_msg)


def _refresh_google_access_token(refresh_token: str, client_id: str, client_secret: str) -> Optional[str]:
    tok, _, _ = _refresh_google_access_token_detailed(refresh_token, client_id, client_secret)
    return tok


def _fetch_instagram_stats(access_token: str) -> tuple[str, dict]:
    """Query Instagram Graph API via linked Page or direct IG user for total views and comments."""
    ig_id = None
    username = "Instagram Account"

    pages_r = requests.get(
        "https://graph.facebook.com/v20.0/me/accounts",
        params={"fields": "instagram_business_account{id,username}", "access_token": access_token},
        timeout=15,
    )
    if pages_r.ok:
        for p in pages_r.json().get("data") or []:
            ig = p.get("instagram_business_account")
            if ig and ig.get("id"):
                ig_id = ig["id"]
                username = ig.get("username") or username
                break

    if not ig_id:
        me_r = requests.get(
            "https://graph.instagram.com/me",
            params={"fields": "id,username", "access_token": access_token},
            timeout=15,
        )
        if me_r.ok:
            me = me_r.json()
            ig_id = me.get("id")
            username = me.get("username") or username

    total_views = 0
    total_comments = 0
    if ig_id:
        media_r = requests.get(
            f"https://graph.facebook.com/v20.0/{ig_id}/media",
            params={"fields": "id,comments_count,media_type,insights.metric(plays,reach,views)", "limit": 50, "access_token": access_token},
            timeout=15,
        )
        if media_r.ok:
            for m in media_r.json().get("data") or []:
                total_comments += int(m.get("comments_count") or 0)
                ins = (m.get("insights") or {}).get("data") or []
                for metric in ins:
                    if metric.get("name") in ("views", "plays", "reach"):
                        vals = metric.get("values") or []
                        if vals:
                            total_views += int(vals[0].get("value") or 0)
                        break

    return username, {"views": total_views, "comments": total_comments}


def get_formatted_social_status(token: Optional[str]) -> dict:
    conns = get_social_connections(token, include_secrets=False)
    creds = _resolve_oauth_creds(token)
    yt = conns.get("youtube")
    if yt and ((yt.get("stats") or {}).get("total_videos") is None):
        # Backfill total_videos & recent_videos once for already-connected channels
        try:
            conns_sec = get_social_connections(token, include_secrets=True)
            yt_sec = conns_sec.get("youtube") or {}
            if yt_sec.get("access_token"):
                tok_str = yt_sec["access_token"]
                try:
                    name, new_stats = _fetch_youtube_stats(tok_str)
                except Exception:
                    ntok = _refresh_google_access_token(
                        yt_sec.get("refresh_token", ""), creds["youtube_client_id"], creds["youtube_client_secret"]
                    )
                    if ntok:
                        name, new_stats = _fetch_youtube_stats(ntok)
                        tok_str = ntok
                    else:
                        raise
                upsert_social_connection(token, "youtube", account_name=name, access_token=tok_str, stats=new_stats)
                conns = get_social_connections(token, include_secrets=False)
                yt = conns.get("youtube")
        except Exception:
            pass
    ig = conns.get("instagram")
    yt_stats = (yt or {}).get("stats") or {}
    ig_stats = (ig or {}).get("stats") or {}
    return {
        "youtube": {
            "connected": bool(yt),
            "has_oauth_creds": bool(creds["youtube_client_id"] and creds["youtube_client_secret"]),
            "account_name": (yt or {}).get("account_name", ""),
            "channel_handle": yt_stats.get("channel_handle", ""),
            "avatar_url": yt_stats.get("avatar_url", ""),
            "views": yt_stats.get("views"),
            "subscribers": yt_stats.get("subscribers"),
            "total_videos": yt_stats.get("total_videos"),
            "recent_videos": yt_stats.get("recent_videos") or [],
            "updated_at": (yt or {}).get("updated_at"),
        },
        "instagram": {
            "connected": bool(ig),
            "has_oauth_creds": bool(creds["instagram_client_id"] and creds["instagram_client_secret"]),
            "account_name": (ig or {}).get("account_name", ""),
            "views": ig_stats.get("views"),
            "comments": ig_stats.get("comments"),
            "updated_at": (ig or {}).get("updated_at"),
        },
    }


@router.get("/api/social/status")
def social_status(x_user_token: Optional[str] = Header(default="default")):
    return get_formatted_social_status(x_user_token)


@router.get("/api/social/youtube/auth")
def youtube_oauth_start(request: Request, x_user_token: Optional[str] = Header(default="default")):
    creds = _resolve_oauth_creds(x_user_token)
    if not creds["youtube_client_id"] or not creds["youtube_client_secret"]:
        raise HTTPException(400, "Add YouTube OAuth Client ID & Secret in API Keys first.")
    from google_auth_oauthlib.flow import Flow

    base = str(request.base_url).rstrip("/")
    redirect_uri = os.getenv("YOUTUBE_REDIRECT_URI", f"{base}/api/social/youtube/callback")
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": creds["youtube_client_id"],
                "client_secret": creds["youtube_client_secret"],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        scopes=["https://www.googleapis.com/auth/youtube.readonly"],
        redirect_uri=redirect_uri,
    )
    state_val = secrets.token_urlsafe(32)
    auth_url, _ = flow.authorization_url(state=state_val, prompt="consent", access_type="offline")
    save_oauth_state(
        x_user_token,
        state_val,
        "youtube",
        code_verifier=getattr(flow, "code_verifier", "") or "",
        redirect_uri=redirect_uri,
    )
    return {"auth_url": auth_url, "redirect_uri": redirect_uri}


@router.get("/api/social/youtube/callback")
def youtube_oauth_callback(request: Request, code: str = "", state: str = ""):
    user = consume_oauth_state(state, "youtube")
    if not code or not user:
        raise HTTPException(400, "Invalid or expired YouTube OAuth state.")
    tok = user["token"]
    creds = _resolve_oauth_creds(tok)
    from google_auth_oauthlib.flow import Flow

    os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"
    base = str(request.base_url).rstrip("/")
    redirect_uri = user.get("redirect_uri") or os.getenv("YOUTUBE_REDIRECT_URI", f"{base}/api/social/youtube/callback")
    flow = Flow.from_client_config(
        {
            "web": {
                "client_id": creds["youtube_client_id"],
                "client_secret": creds["youtube_client_secret"],
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        },
        scopes=["https://www.googleapis.com/auth/youtube.readonly"],
        redirect_uri=redirect_uri,
    )
    if user.get("code_verifier"):
        flow.code_verifier = user["code_verifier"]
    flow.fetch_token(code=code)
    c = flow.credentials
    account_name, stats = _fetch_youtube_stats(c.token)
    upsert_social_connection(
        tok, "youtube", account_name=account_name,
        access_token=c.token or "", refresh_token=c.refresh_token or "",
        expires_at=c.expiry, stats=stats,
    )
    log_activity(tok, "module_social", "youtube_connected", topic_or_context=account_name, payload=stats)
    return RedirectResponse("/?social=youtube_connected", status_code=303)


@router.get("/api/social/instagram/auth")
def instagram_oauth_start(request: Request, x_user_token: Optional[str] = Header(default="default")):
    creds = _resolve_oauth_creds(x_user_token)
    if not creds["instagram_client_id"] or not creds["instagram_client_secret"]:
        raise HTTPException(400, "Add Instagram App ID & Secret in API Keys first.")
    base = str(request.base_url).rstrip("/")
    redirect_uri = os.getenv("INSTAGRAM_REDIRECT_URI", f"{base}/api/social/instagram/callback")
    state_val = secrets.token_urlsafe(32)
    save_oauth_state(x_user_token, state_val, "instagram")
    params = urlencode({
        "client_id": creds["instagram_client_id"],
        "redirect_uri": redirect_uri,
        "state": state_val,
        "scope": "instagram_basic,instagram_manage_insights,pages_show_list",
        "response_type": "code",
    })
    return {"auth_url": f"https://www.facebook.com/v20.0/dialog/oauth?{params}", "redirect_uri": redirect_uri}


@router.get("/api/social/instagram/callback")
def instagram_oauth_callback(request: Request, code: str = "", state: str = ""):
    user = consume_oauth_state(state, "instagram")
    if not code or not user:
        raise HTTPException(400, "Invalid or expired Instagram OAuth state.")
    tok = user["token"]
    creds = _resolve_oauth_creds(tok)
    base = str(request.base_url).rstrip("/")
    redirect_uri = os.getenv("INSTAGRAM_REDIRECT_URI", f"{base}/api/social/instagram/callback")
    token_r = requests.get(
        "https://graph.facebook.com/v20.0/oauth/access_token",
        params={
            "client_id": creds["instagram_client_id"],
            "client_secret": creds["instagram_client_secret"],
            "redirect_uri": redirect_uri,
            "code": code,
        },
        timeout=15,
    )
    if not token_r.ok:
        raise HTTPException(502, f"Instagram token exchange failed: {token_r.text[:200]}")
    access_token = token_r.json().get("access_token", "")
    account_name, stats = _fetch_instagram_stats(access_token)
    upsert_social_connection(tok, "instagram", account_name=account_name, access_token=access_token, stats=stats)
    log_activity(tok, "module_social", "instagram_connected", topic_or_context=account_name, payload=stats)
    return RedirectResponse("/?social=instagram_connected", status_code=303)


@router.post("/api/social/refresh")
def refresh_social_stats(x_user_token: Optional[str] = Header(default="default")):
    """Refresh live views/subscribers/comments from connected YouTube & Instagram OAuth tokens and promote the newest YouTube upload."""
    from core.db import upsert_project_state

    conns = get_social_connections(x_user_token, include_secrets=True)
    creds = _resolve_oauth_creds(x_user_token)
    refreshed = []
    latest_video = None

    if "youtube" in conns and conns["youtube"].get("access_token"):
        yt = conns["youtube"]
        tok_str = yt["access_token"]
        new_expires_at: Optional[datetime] = None
        try:
            name, stats = _fetch_youtube_stats(tok_str)
        except Exception as first_err:
            new_tok, refreshed_exp, err_msg = _refresh_google_access_token_detailed(
                yt.get("refresh_token", ""), creds["youtube_client_id"], creds["youtube_client_secret"]
            )
            if new_tok:
                try:
                    name, stats = _fetch_youtube_stats(new_tok)
                except Exception as second_err:
                    raise HTTPException(
                        status_code=502,
                        detail=f"YouTube API sync failed after token refresh: {second_err}",
                    )
                tok_str = new_tok
                new_expires_at = refreshed_exp
            else:
                low_err = (err_msg or "").lower()
                if any(k in low_err for k in ("invalid_grant", "unauthorized", "missing_credentials")):
                    raise HTTPException(
                        status_code=401,
                        detail="YouTube session expired or revoked. Please reconnect YouTube in Settings.",
                    )
                raise HTTPException(
                    status_code=502,
                    detail=f"YouTube token refresh failed: {err_msg or first_err}",
                )
        upsert_social_connection(
            x_user_token,
            "youtube",
            account_name=name,
            access_token=tok_str,
            refresh_token=yt.get("refresh_token", ""),
            expires_at=new_expires_at,
            stats=stats,
        )
        refreshed.append("youtube")
        recents = sorted(
            stats.get("recent_videos") or [],
            key=lambda rv: rv.get("published_at_full") or rv.get("published_at") or "",
            reverse=True,
        )
        if recents:
            rv0 = recents[0]
            latest_video = rv0
            vid = rv0.get("id") or ""
            if vid:
                upsert_project_state(
                    x_user_token,
                    slug=f"yt_{vid.lower()}",
                    title=rv0.get("title") or f"YouTube Upload ({vid})",
                    status="live",
                    last_module="youtube_oauth",
                    last_action="youtube_sync",
                    youtube_url=rv0.get("url") or f"https://www.youtube.com/watch?v={vid}",
                    meta={
                        "views": int(rv0.get("views") or 0),
                        "published_at": rv0.get("published_at_full") or rv0.get("published_at") or "",
                    },
                )
                log_activity(
                    x_user_token,
                    "module_social",
                    "youtube_synced",
                    topic_or_context=rv0.get("title") or name,
                    slug=f"yt_{vid.lower()}",
                    payload={"video": rv0},
                )

    if "instagram" in conns and conns["instagram"].get("access_token"):
        ig = conns["instagram"]
        try:
            name, stats = _fetch_instagram_stats(ig["access_token"])
            upsert_social_connection(x_user_token, "instagram", account_name=name, access_token=ig["access_token"], stats=stats)
            refreshed.append("instagram")
        except Exception:
            pass

    return {"refreshed": refreshed, "latest_video": latest_video, **get_formatted_social_status(x_user_token)}


@router.post("/api/social/disconnect")
def disconnect_social(req: DisconnectReq, x_user_token: Optional[str] = Header(default="default")):
    delete_social_connection(x_user_token, req.platform)
    return {"ok": True, **get_formatted_social_status(x_user_token)}
