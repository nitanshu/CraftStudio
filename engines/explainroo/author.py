"""Explainroo Storyboard Author (script.md + scenes.js compiler) for CraftStudio."""
import json
import os
import re
from typing import Any, Optional

from core.llm import call_llm

EXPLAINROO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "..", "explainroo")
)
_LUCIDE_JSON = os.path.join(EXPLAINROO_ROOT, "engine", "icons", "lucide.json")
_SAFE_COLORS = ("blue", "teal", "green", "orange", "purple", "red", "pink")
_DEFAULT_ICONS = (
    "layers", "server", "cpu", "database", "network", "zap", "shield-check",
    "activity", "arrow-up", "check", "sparkles", "globe", "lock", "code",
    "git-branch", "clock", "boxes", "file-text", "compass", "flame", "lightbulb",
    "terminal", "cloud", "workflow",
)

_ICON_CACHE: Optional[set[str]] = None


def _load_valid_icons() -> set[str]:
    global _ICON_CACHE
    if _ICON_CACHE is not None:
        return _ICON_CACHE
    try:
        if os.path.exists(_LUCIDE_JSON):
            with open(_LUCIDE_JSON) as f:
                data = json.load(f)
            if isinstance(data, dict):
                _ICON_CACHE = set(data.keys())
                return _ICON_CACHE
    except Exception:
        pass
    _ICON_CACHE = set(_DEFAULT_ICONS)
    return _ICON_CACHE


def _safe_icon(name: Optional[str], fallback: str = "layers") -> str:
    cand = re.sub(r"[^a-z0-9-]", "", (name or "").strip().lower())
    icons = _load_valid_icons()
    if cand in icons:
        return cand
    return fallback if fallback in icons else "layers"


def _safe_color(color: Optional[str], idx: int = 0) -> str:
    c = (color or "").strip().lower()
    return c if c in _SAFE_COLORS else _SAFE_COLORS[idx % len(_SAFE_COLORS)]


def _js_str(val: Any) -> str:
    return json.dumps(str(val or ""))


def _ensure_cue(text: str, tag: str) -> str:
    clean_tag = re.sub(r"[^a-zA-Z0-9_]", "", tag or "cue")
    marker = f"[#{clean_tag}]"
    if marker in text:
        return text
    words = text.split()
    if not words:
        return marker
    pos = min(len(words) - 1, max(1, len(words) // 2))
    words.insert(pos, marker)
    return " ".join(words)


def _compile_storyboard(sb: dict, topic: str) -> tuple[str, str]:
    """Compile validated Explainroo storyboard JSON into idiomatic script.md and scenes.js."""
    title = str(sb.get("title") or topic or "Explainer").strip()
    raw_scenes = sb.get("scenes") or []
    if not raw_scenes:
        raise ValueError("Storyboard must include scenes")

    md_lines = [f"# {title}", ""]
    js_imports = "import { bigNumber, body, heading, question, steps, takeaways, unit } from './format.js';\n\nexport default {"
    js_methods = []

    used_ids: set[str] = set()
    for idx, sc in enumerate(raw_scenes):
        raw_id = re.sub(r"[^a-z0-9_]", "", str(sc.get("id") or f"scene_{idx + 1}").lower()) or f"scene_{idx + 1}"
        if raw_id[0].isdigit():
            raw_id = f"s_{raw_id}"
        sc_id = raw_id
        while sc_id in used_ids:
            sc_id = f"{raw_id}_{idx + 1}"
        used_ids.add(sc_id)

        kind = str(sc.get("kind") or ("question" if idx == 0 else ("takeaways" if idx == len(raw_scenes) - 1 else "steps"))).lower()
        speech = str(sc.get("speech") or sc.get("narration") or title).strip()
        head_txt = str(sc.get("heading") or sc.get("title") or title).strip()

        if kind == "question":
            icon = _safe_icon(sc.get("icon"), "sparkles")
            color = _safe_color(sc.get("color"), 0)
            note = str(sc.get("note") or "").strip()
            speech = _ensure_cue(speech, "hook")
            md_lines.append(f"## {sc_id} {{lead=0.2}}")
            md_lines.append(speech)
            md_lines.append("")

            body_lines = [
                f"  {sc_id}(s) {{",
                f"    question(s, {_js_str(head_txt)}, {{ icon: {_js_str(icon)}, color: {_js_str(color)} }});",
            ]
            if note:
                body_lines.append("    const u = unit(s);")
                body_lines.append(
                    f"    s.note({_js_str(note[:54])}, {{ x: s.cx, y: s.safe.bottom - u * 8, size: u * 4.8, at: '#hook' }});"
                )
            body_lines.append("  },")
            js_methods.append("\n".join(body_lines))

        elif kind == "number":
            raw_val = sc.get("value", 3)
            try:
                val = float(raw_val)
                val_num = int(val) if val.is_integer() else round(val, 1)
            except Exception:
                val_num = 3
            prefix = str(sc.get("prefix") or "")[:6]
            suffix = str(sc.get("suffix") or "")[:18]
            caption = str(sc.get("caption") or "")[:54]
            icon = _safe_icon(sc.get("icon"), "activity")
            color = _safe_color(sc.get("color"), idx)
            speech = _ensure_cue(_ensure_cue(speech, "num"), "icon")
            md_lines.append(f"## {sc_id}")
            md_lines.append(speech)
            md_lines.append("")

            js_methods.append("\n".join([
                f"  {sc_id}(s) {{",
                f"    heading(s, {_js_str(head_txt)}, {{ at: 0 }});",
                f"    bigNumber(s, {val_num}, {{ prefix: {_js_str(prefix)}, suffix: {_js_str(suffix)}, caption: {_js_str(caption)}, at: '#num', captionAt: '#num' }});",
                "    const u = unit(s);",
                f"    if (!s.portrait) s.icon({_js_str(icon)}, {{ x: s.cx + s.safe.w * 0.30, y: s.cy - u * 4, size: u * 15, color: {_js_str(color)}, at: '#icon' }});",
                "  },",
            ]))

        elif kind == "takeaways":
            items = sc.get("bullets") or sc.get("steps") or []
            norm_items = []
            for b_i, b in enumerate(items[:4]):
                b_txt = str(b.get("text") or b.get("label") or f"Point {b_i + 1}")[:64] if isinstance(b, dict) else str(b)[:64]
                cue = re.sub(r"[^a-zA-Z0-9_]", "", (b.get("cue_tag") if isinstance(b, dict) else "") or f"sum{b_i + 1}")
                speech = _ensure_cue(speech, cue)
                norm_items.append((b_txt, cue))
            if not norm_items:
                speech = _ensure_cue(speech, "sum1")
                norm_items = [(head_txt[:60], "sum1")]
            speech = _ensure_cue(speech, "sum")
            md_lines.append(f"## {sc_id} {{hold=1.2}}")
            md_lines.append(speech)
            md_lines.append("")

            items_js = ",\n".join(
                f"      {{ text: {_js_str(t)}, at: '#{c}' }}" for t, c in norm_items
            )
            js_methods.append("\n".join([
                f"  {sc_id}(s) {{",
                f"    takeaways(s, {_js_str(head_txt)}, [",
                items_js,
                "    ], { at: '#sum' });",
                "  },",
            ]))

        else:
            # Default safe responsive workflow / architecture steps (works horizontally on 16:9 and vertically on 9:16)
            raw_steps = sc.get("steps") or sc.get("bullets") or []
            norm_steps = []
            for st_i, st in enumerate(raw_steps[:4]):
                if isinstance(st, dict):
                    lbl = str(st.get("label") or st.get("text") or f"Step {st_i + 1}")[:28]
                    ic = _safe_icon(st.get("icon"), _DEFAULT_ICONS[(idx + st_i) % len(_DEFAULT_ICONS)])
                    col = _safe_color(st.get("color"), st_i)
                    cue = re.sub(r"[^a-zA-Z0-9_]", "", str(st.get("cue_tag") or f"st{idx}_{st_i + 1}"))
                else:
                    lbl = str(st)[:28]
                    ic = _safe_icon(None, _DEFAULT_ICONS[(idx + st_i) % len(_DEFAULT_ICONS)])
                    col = _safe_color(None, st_i)
                    cue = f"st{idx}_{st_i + 1}"
                speech = _ensure_cue(speech, cue)
                norm_steps.append((lbl, ic, col, cue))

            if len(norm_steps) < 2:
                norm_steps = [
                    ("Input Request", "arrow-up", "blue", f"st{idx}_1"),
                    ("Core Process", "cpu", "teal", f"st{idx}_2"),
                    ("Final Result", "check", "green", f"st{idx}_3"),
                ]
                for _, _, _, c in norm_steps:
                    speech = _ensure_cue(speech, c)

            md_lines.append(f"## {sc_id}")
            md_lines.append(speech)
            md_lines.append("")

            steps_js = ",\n".join(
                f"      {{ label: {_js_str(l)}, icon: {_js_str(ic)}, color: {_js_str(col)}, at: '#{c}' }}"
                for l, ic, col, c in norm_steps
            )
            js_methods.append("\n".join([
                f"  {sc_id}(s) {{",
                f"    heading(s, {_js_str(head_txt)}, {{ at: 0 }});",
                "    steps(s, [",
                steps_js,
                "    ]);",
                "  },",
            ]))

    scenes_js = js_imports + "\n" + "\n\n".join(js_methods) + "\n};\n"
    script_md = "\n".join(md_lines).strip() + "\n"
    return script_md, scenes_js


def _fallback_storyboard(topic: str, content: str = "", target_seconds: int = 60) -> dict:
    """Create a deterministic, grounded 4-scene Explainroo storyboard without fabrication."""
    clean_topic = (topic or "System Architecture").strip()
    clauses = [
        re.sub(r"\s+", " ", s.strip())
        for s in re.split(r"[.!?\n]+", (content or "").strip())
        if len(s.strip()) >= 12
    ]
    c1 = clauses[0][:95] if len(clauses) > 0 else f"Modern apps need a reliable way to handle {clean_topic} at scale."
    c2 = clauses[1][:95] if len(clauses) > 1 else f"Requests flow cleanly through structured components inside {clean_topic}."
    c3 = clauses[2][:95] if len(clauses) > 2 else f"Each stage stays isolated so failures do not cascade across {clean_topic}."

    return {
        "title": clean_topic,
        "scenes": [
            {
                "id": "question",
                "kind": "question",
                "heading": f"How does *{clean_topic}* work?",
                "icon": "sparkles",
                "color": "blue",
                "note": "simple visual breakdown",
                "speech": f"What actually makes [#hook] {clean_topic} work under the hood? Let's break it down simply.",
            },
            {
                "id": "how_it_works",
                "kind": "steps",
                "heading": f"Core flow in *{clean_topic}*",
                "steps": [
                    {"label": "Incoming Data", "icon": "arrow-up", "color": "blue", "cue_tag": "in"},
                    {"label": "Processing Core", "icon": "cpu", "color": "teal", "cue_tag": "proc"},
                    {"label": "Verified Output", "icon": "check", "color": "green", "cue_tag": "out"},
                ],
                "speech": f"First, [#in] inputs enter cleanly. Then [#proc] the core engine handles {c1.rstrip('.')} cleanly, delivering [#out] reliable results.",
            },
            {
                "id": "architecture_scale",
                "kind": "steps",
                "heading": "Why the structure *scales*",
                "steps": [
                    {"label": "Isolate Load", "icon": "layers", "color": "orange", "cue_tag": "iso"},
                    {"label": "Parallel Workers", "icon": "server", "color": "purple", "cue_tag": "par"},
                    {"label": "Stay Resilient", "icon": "shield-check", "color": "green", "cue_tag": "res"},
                ],
                "speech": f"[#iso] {c2.rstrip('.')}. Splitting work across [#par] independent workers ensures [#res] the pipeline stays resilient under spikes.",
            },
            {
                "id": "summary",
                "kind": "takeaways",
                "heading": "What to remember",
                "bullets": [
                    {"text": f"*{clean_topic}* separates each stage clearly", "cue_tag": "s1"},
                    {"text": c3[:58] if len(c3) > 10 else "Failures stay *isolated* safely", "cue_tag": "s2"},
                    {"text": "Clean stages scale *predictably*", "cue_tag": "s3"},
                ],
                "speech": f"[#sum] To sum up: [#s1] clear stages organize the flow, [#s2] failures stay isolated, and [#s3] that keeps {clean_topic} fast and reliable.",
            },
        ],
    }


def build_explainroo_files(
    topic: str,
    content: str = "",
    angle: str = "",
    target_seconds: int = 60,
    token: Optional[str] = None,
) -> dict[str, Any]:
    """Generate (script.md, scenes.js, storyboard) aligned to Explainroo's narrated-explainer format."""
    dur = max(25, min(300, int(target_seconds or 60)))
    scene_count = 4 if dur <= 45 else (5 if dur <= 75 else 6)
    ctx_notes = (content or "").strip()[:3500]
    angle_line = f"Focus angle: {angle}" if angle else ""

    prompt = f"""You are an Explainroo technical explainer video director.
Design a concise, clear, engaging {scene_count}-scene explainer storyboard for:
Topic: "{topic}"
{angle_line}
Target duration: ~{dur} seconds total.
Source content / notes provided by user (stay grounded in these facts, never invent benchmarks or fake stats):
{ctx_notes or '(General high-level conceptual walkthrough for this topic)'}

STRICT RULES:
1. Return EXACTLY {scene_count} concrete, topic-specific scenes (never just 3 generic scenes, and NEVER copy placeholder strings like "short subtitle", "Step One", "Gather Data", or "point one").
2. Scene 1 must be `kind: "question"` with an engaging question containing *one* emphasized word in asterisks (e.g. "How does *Kafka* scale?") and an optional concrete 3-4 word `note` tailored to "{topic}" (or empty string `""`).
3. Middle scenes ({scene_count - 2} scenes) alternate rich `kind: "steps"` (3 concrete topic-specific labels of 2-3 words each + distinct Lucide icons) and `kind: "number"` ONLY if an exact real number appears in the topic/notes (e.g., 10 in "Top 10", or an exact source number — never invent fake stats!).
4. Final scene must be `kind: "takeaways"` with 3 crisp topic-specific takeaways.
5. Keep sentences natural and conversational (8 to 16 words per sentence, matching ~{dur}s pacing).
6. Include `[#cue_tag]` inside `speech` for every step `cue_tag`! Use `{{shown|spoken}}` for tricky acronyms if helpful.
7. Only use common Lucide icons: layers, server, cpu, database, network, zap, shield-check, activity, arrow-up, check, sparkles, globe, lock, code, git-branch, clock, boxes, file-text, compass, flame, lightbulb, terminal, cloud, workflow.

Return STRICT JSON matching this structure (fill every field with specific content for "{topic}"):
{{
  "title": "{topic}",
  "scenes": [
    {{
      "id": "question",
      "kind": "question",
      "heading": "Why does *<key term>* matter?",
      "icon": "sparkles",
      "color": "blue",
      "note": "3-word visual tagline",
      "speech": "Opening hook [#hook] tailored to {topic}."
    }},
    {{
      "id": "workflow",
      "kind": "steps",
      "heading": "How it *works*",
      "steps": [
        {{"label": "<concrete label 1>", "icon": "zap", "color": "blue", "cue_tag": "st1"}},
        {{"label": "<concrete label 2>", "icon": "cpu", "color": "teal", "cue_tag": "st2"}},
        {{"label": "<concrete label 3>", "icon": "check", "color": "green", "cue_tag": "st3"}}
      ],
      "speech": "First [#st1] explain label 1. Then [#st2] explain label 2, yielding [#st3] explain label 3."
    }},
    {{
      "id": "summary",
      "kind": "takeaways",
      "heading": "What to remember",
      "bullets": [
        {{"text": "<specific takeaway 1 with *keyword*>", "cue_tag": "s1"}},
        {{"text": "<specific takeaway 2 with *keyword*>", "cue_tag": "s2"}},
        {{"text": "<specific takeaway 3 with *keyword*>", "cue_tag": "s3"}}
      ],
      "speech": "[#sum] Remember three key takeaways: [#s1] first point, [#s2] second point, and [#s3] third point."
    }}
  ]
}}"""

    storyboard = None
    raw = call_llm(prompt, json_mode=True, token=token)
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict) and isinstance(parsed.get("scenes"), list) and len(parsed["scenes"]) >= 2:
                storyboard = parsed
        except Exception:
            storyboard = None

    if not storyboard:
        storyboard = _fallback_storyboard(topic, content=ctx_notes, target_seconds=dur)

    script_md, scenes_js = _compile_storyboard(storyboard, topic)
    return {
        "storyboard": storyboard,
        "script_md": script_md,
        "scenes_js": scenes_js,
    }
