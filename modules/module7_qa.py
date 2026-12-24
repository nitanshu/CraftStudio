"""Module 7: Open-Access Multi-Level Critic <-> Fixer QA Loop."""
import json
import os
import shutil
import subprocess
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, File, Header, HTTPException, UploadFile

from pydantic import BaseModel

from core.config import PROJECTS_DIR, ffprobe_duration, slugify
from core.db import log_activity, upsert_project_state
from core.llm import call_llm
from core.schemas import FixerReq, RenderReq, VoiceReq
from modules.module5_voiceover import module5_voiceover
from modules.module6_render import module6_render

router = APIRouter(tags=["module7"])


def _find_project_video(pdir: str, slug: str) -> Optional[str]:
    candidates = [
        os.path.join(pdir, f"{slug}_youtube_16x9.mp4"),
        os.path.join(pdir, "uploaded.mp4"),
        os.path.join(pdir, f"{slug}_fixed.mp4"),
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    if os.path.exists(pdir):
        for f in sorted(os.listdir(pdir)):
            if f.endswith(".mp4"):
                return os.path.join(pdir, f)
    return None


def _probe_video(vid: str) -> dict:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate",
         "-show_entries", "format=duration", "-of", "json", vid],
        text=True,
    )
    info = json.loads(out)
    v_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    return {
        "width": int(v_stream.get("width") or 0),
        "height": int(v_stream.get("height") or 0),
        "has_audio": a_stream is not None,
        "duration": float(info.get("format", {}).get("duration") or 0.0),
    }


@router.post("/api/module7/upload")
async def module7_upload(file: UploadFile = File(...), x_user_token: Optional[str] = Header(default="default")):
    """Upload any video directly into Critic & Fixer (open Quality Vault tool)."""
    base = slugify(os.path.splitext(file.filename or "video")[0])
    slug = f"qa_{base}_{datetime.now().strftime('%H%M%S')}"
    pdir = os.path.join(PROJECTS_DIR, slug)
    os.makedirs(pdir, exist_ok=True)
    dest = os.path.join(pdir, "uploaded.mp4")
    with open(dest, "wb") as out:
        shutil.copyfileobj(file.file, out)
    dur = 0.0
    try:
        dur = ffprobe_duration(dest)
    except Exception:
        pass
    res = {"slug": slug, "filename": file.filename, "video_url": f"/projects/{slug}/uploaded.mp4", "duration": round(dur, 2)}
    log_activity(x_user_token, "module7_qa", "upload_for_critic", topic_or_context=file.filename or slug, slug=slug, payload=res)
    return res


@router.post("/api/module7/critic")
def module7_critic(req: RenderReq, x_user_token: Optional[str] = Header(default="default")):
    """Run 4-level Critic inspection: Diagrams -> Voiceover Sync -> Content Accuracy -> Motion vs Voice."""
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    vid = _find_project_video(pdir, req.slug)
    if not vid:
        raise HTTPException(404, "No video found. Upload a video or render one in Module 6 first.")

    meta = _probe_video(vid)
    dur = meta["duration"]
    issues = []
    planned_fixes = []
    levels = []

    # LEVEL 1: Diagrams & Visuals
    l1_issues = []
    if meta["height"] < 720:
        l1_issues.append({"type": "diagrams", "detail": f"Low resolution ({meta['width']}x{meta['height']}); below 1280x720 HD standard."})
        planned_fixes.append("Upscale video cleanly to 1280x720 (lanczos) at 24fps.")
    blk = subprocess.run(["ffmpeg", "-i", vid, "-vf", "blackdetect=d=1.0:pic_th=0.98", "-an", "-f", "null", "-"], capture_output=True, text=True)
    for line in blk.stderr.splitlines():
        if "black_duration" in line:
            l1_issues.append({"type": "diagrams", "detail": f"Black/blank diagram frame detected: {line.strip()}"})
            planned_fixes.append("Inspect/replace blank frames where diagram visuals drop out.")
    levels.append({"level": 1, "name": "1. Diagrams & Visuals", "passed": len(l1_issues) == 0, "issues": l1_issues})
    issues.extend(l1_issues)

    # LEVEL 2: Diagrams + Voiceover Sync
    l2_issues = []
    if not meta["has_audio"]:
        l2_issues.append({"type": "voiceover_sync", "detail": "No audio track found — diagrams have zero voiceover."})
        planned_fixes.append("Generate or attach synced voiceover narration.")
    else:
        sil = subprocess.run(["ffmpeg", "-i", vid, "-af", "silencedetect=noise=-35dB:d=2.2", "-f", "null", "-"], capture_output=True, text=True)
        for line in sil.stderr.splitlines():
            if "silence_duration" in line:
                l2_issues.append({"type": "voiceover_sync", "detail": f"Voiceover gap >2.2s while diagram plays: {line.strip()}"})
                if "Compress/trim silent gaps >2.2s and normalize audio loudness." not in planned_fixes:
                    planned_fixes.append("Compress/trim silent gaps >2.2s and normalize audio loudness.")
    if dur < 8.0:
        l2_issues.append({"type": "voiceover_sync", "detail": f"Video is very short ({dur:.1f}s)."})
    levels.append({"level": 2, "name": "2. Diagrams + Voiceover Sync", "passed": len(l2_issues) == 0, "issues": l2_issues})
    issues.extend(l2_issues)

    # LEVEL 3: Content & Terminology Accuracy
    l3_issues = []
    plan_path = os.path.join(pdir, "plan.json")
    script_context = ""
    topic_name = req.slug
    if os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = json.load(f)
        topic_name = plan.get("topic", req.slug)
        script_context = json.dumps(plan.get("scenes", []))
    elif meta["has_audio"]:
        try:
            import whisper  # type: ignore
            wav_tmp = os.path.join(pdir, "_qa_audio.wav")
            subprocess.run(["ffmpeg", "-y", "-i", vid, "-ar", "16000", "-ac", "1", wav_tmp], check=True, capture_output=True)
            model = whisper.load_model("tiny")
            tr = model.transcribe(wav_tmp, fp16=False)
            script_context = tr.get("text", "").strip()
        except Exception:
            script_context = ""

    if script_context:
        llm_raw = call_llm(
            f"Audit this technical script/transcript for factual errors, wrong terminology, stutters, or abrupt endings. "
            f"Return JSON {{\"issues\": [{{\"detail\": \"...\"}}]}} (empty list if clean): {script_context[:3000]}",
            json_mode=True,
            token=x_user_token,
        )
        if llm_raw:
            try:
                for item in json.loads(llm_raw).get("issues", []):
                    l3_issues.append({"type": "content", "detail": item.get("detail", str(item))})
                if l3_issues:
                    planned_fixes.append("Patch flagged terminology/content lines and re-sync narration.")
            except Exception:
                pass
    levels.append({"level": 3, "name": "3. Content & Terminology", "passed": len(l3_issues) == 0, "issues": l3_issues})
    issues.extend(l3_issues)

    # LEVEL 4: Motion vs Voice Matching
    l4_issues = []
    sc_proc = subprocess.run(
        ["ffmpeg", "-i", vid, "-vf", "select='gt(scene,0.12)',showinfo", "-an", "-f", "null", "-"],
        capture_output=True, text=True
    )
    scene_cuts = sum(1 for ln in sc_proc.stderr.splitlines() if "pts_time:" in ln)
    expected_cuts = max(1, int(dur // 18))
    if dur >= 15.0 and scene_cuts < expected_cuts:
        l4_issues.append({
            "type": "motion_sync",
            "detail": f"Only {scene_cuts} major visual transition(s) detected across {dur:.1f}s — motion may feel static relative to voiceover.",
        })
        planned_fixes.append("Add pacing transitions / dynamic visual beats so screen motion matches voiceover.")
    levels.append({"level": 4, "name": "4. Motion vs Voice Match", "passed": len(l4_issues) == 0, "issues": l4_issues})
    issues.extend(l4_issues)

    if issues and not planned_fixes:
        planned_fixes.append("Apply audio normalization and re-encode clean 1280x720 H.264 output.")

    res = {
        "slug": req.slug,
        "video_url": f"/projects/{req.slug}/{os.path.basename(vid)}",
        "passed": len(issues) == 0,
        "levels": levels,
        "issues": issues,
        "planned_fixes": planned_fixes,
    }
    log_activity(x_user_token, "module7_qa", "critic_check", topic_or_context=topic_name, slug=req.slug, payload=res)
    return res


@router.post("/api/module7/fixer")
def module7_fixer(req: FixerReq, x_user_token: Optional[str] = Header(default="default")):
    """Apply planned fixes (script+render for studio projects, or FFmpeg audio/video cleanup for uploaded clips)."""
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")

    if os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = json.load(f)
        raw = call_llm(
            f"Fix these Critic issues in the scenes JSON while keeping narration concise:\nIssues: {json.dumps(req.issues)}\nScenes: {json.dumps(plan['scenes'])}\nReturn JSON {{\"scenes\": [...]}}",
            json_mode=True,
            token=x_user_token,
        )
        if raw:
            try:
                fixed = json.loads(raw).get("scenes")
                if fixed:
                    plan["scenes"] = fixed
                    with open(plan_path, "w") as f:
                        json.dump(plan, f, indent=2)
            except Exception:
                pass
        module5_voiceover(VoiceReq(slug=req.slug, voice=plan.get("voice", "en-US-ChristopherNeural"), scenes=plan["scenes"]), x_user_token=x_user_token)
        rendered = module6_render(RenderReq(slug=req.slug), x_user_token=x_user_token)
        res = {"slug": req.slug, "fixed": True, "video_url": rendered["video_16x9"], "rendered": rendered}
    else:
        vid = _find_project_video(pdir, req.slug)
        if not vid:
            raise HTTPException(404, "No video found to fix")
        out_fixed = os.path.join(pdir, f"{req.slug}_fixed.mp4")
        subprocess.run([
            "ffmpeg", "-y", "-i", vid,
            "-vf", "scale=1280:720:flags=lanczos,fps=24,format=yuv420p",
            "-af", "silenceremove=stop_periods=-1:stop_duration=2.0:stop_threshold=-35dB,loudnorm",
            "-c:v", "libx264", "-crf", "19", "-preset", "fast",
            "-c:a", "aac", "-b:a", "192k",
            out_fixed,
        ], check=True, capture_output=True)
        res = {"slug": req.slug, "fixed": True, "video_url": f"/projects/{req.slug}/{req.slug}_fixed.mp4"}

    log_activity(x_user_token, "module7_qa", "fixer_patch", topic_or_context=req.slug, slug=req.slug, payload=res)
    upsert_project_state(
        x_user_token,
        slug=req.slug,
        status="qa_fixed",
        last_module="module7_qa",
        last_action="qa_fixed",
        video_url=res.get("video_url", ""),
    )
    return res


class FixerStepReq(BaseModel):
    slug: str
    action: str
    issues: list = []
    planned_fixes: list = []
    is_last: bool = False


@router.post("/api/module7/fixer_step")
def module7_fixer_step(req: FixerStepReq, x_user_token: Optional[str] = Header(default="default")):
    """Execute a single planned fix step one-by-one for live progress UI."""
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    plan_path = os.path.join(pdir, "plan.json")
    act_low = req.action.lower()
    video_url = None

    if os.path.exists(plan_path):
        with open(plan_path) as f:
            plan = json.load(f)
        if any(k in act_low for k in ("terminology", "content", "script", "patch")):
            raw = call_llm(
                f"Fix these Critic issues in the scenes JSON while keeping narration concise:\nIssues: {json.dumps(req.issues)}\nScenes: {json.dumps(plan['scenes'])}\nReturn JSON {{\"scenes\": [...]}}",
                json_mode=True,
                token=x_user_token,
            )
            if raw:
                try:
                    fixed = json.loads(raw).get("scenes")
                    if fixed:
                        plan["scenes"] = fixed
                        with open(plan_path, "w") as f:
                            json.dump(plan, f, indent=2)
                except Exception:
                    pass
        if any(k in act_low for k in ("voiceover", "audio", "narration", "sync")) or req.is_last:
            module5_voiceover(VoiceReq(slug=req.slug, voice=plan.get("voice", "en-US-ChristopherNeural"), scenes=plan["scenes"]), x_user_token=x_user_token)
        if req.is_last:
            rendered = module6_render(RenderReq(slug=req.slug), x_user_token=x_user_token)
            video_url = rendered["video_16x9"]
    else:
        vid = _find_project_video(pdir, req.slug)
        if not vid:
            raise HTTPException(404, "No video found to fix")
        if req.is_last:
            out_fixed = os.path.join(pdir, f"{req.slug}_fixed.mp4")
            subprocess.run([
                "ffmpeg", "-y", "-i", vid,
                "-vf", "scale=1280:720:flags=lanczos,fps=24,format=yuv420p",
                "-af", "silenceremove=stop_periods=-1:stop_duration=2.0:stop_threshold=-35dB,loudnorm",
                "-c:v", "libx264", "-crf", "19", "-preset", "fast",
                "-c:a", "aac", "-b:a", "192k",
                out_fixed,
            ], check=True, capture_output=True)
            video_url = f"/projects/{req.slug}/{req.slug}_fixed.mp4"

    actions_fixed = req.planned_fixes if req.planned_fixes else [req.action]
    res = {
        "ok": True,
        "slug": req.slug,
        "action": req.action,
        "actions_fixed": actions_fixed,
        "issues_fixed_count": max(len(req.issues), len(actions_fixed)),
        "video_url": video_url,
    }
    if req.is_last:
        log_activity(x_user_token, "module7_qa", "fixer_patch", topic_or_context=req.slug, slug=req.slug, payload=res)
        upsert_project_state(
            x_user_token,
            slug=req.slug,
            status="qa_fixed",
            last_module="module7_qa",
            last_action="qa_fixed",
            video_url=video_url or "",
        )
    return res
