"""Smart Prompt -> Engine & Template Advisor for CraftStudio."""
import re
from typing import Any, Optional

from pydantic import BaseModel

from engines.explainer3d.catalog import get_explainer3d_style, recommend_styles_for_topic


class RecommendTemplateReq(BaseModel):
    prompt: str
    angle: str = ""
    aspect_ratio: str = "16:9"


_CHAR_DRAMA_RE = re.compile(
    r"\b(people|person|man|woman|boy|girl|friend|politician|politics|talk|talking|argue|arguing|debate|"
    r"fight|fighting|beaten|beat|hit|punch|slap|chase|story|character|actor|drama|comedy|dialogue|conversation|"
    r"angry|villain|hero|police|soldier|crowd|meeting|speech|interview|pixar|anime|cinematic)\b",
    re.IGNORECASE,
)
_TECH_ARCH_RE = re.compile(
    r"\b(redis|kafka|database|sql|nosql|postgres|mysql|index|clustered|cache|caching|dns|http|tcp|"
    r"api|microservice|sharding|replication|load balancer|kubernetes|docker|cloud|aws|system design|"
    r"distributed|architecture|backend|server|queue|latency|throughput)\b",
    re.IGNORECASE,
)
_KIDS_MATH_RE = re.compile(
    r"\b(kid|kids|child|children|toddler|abcd|alphabet|phonics|1\+2|addition|subtract|multiply|counting|"
    r"numbers|english speaking|nursery|poem|rhyme|school|123)\b",
    re.IGNORECASE,
)
_SCIENCE_RE = re.compile(
    r"\b(space|planet|black hole|galaxy|universe|quantum|physics|atom|biology|cell|dna|virus|"
    r"brain|heart|climate|ocean|earth|gravity|rocket|sun|moon|chemistry|hardware|cpu|gpu|transistor|chip)\b",
    re.IGNORECASE,
)
_GEOPOLITICS_MAP_RE = re.compile(
    r"\b(strait|hormuz|hormones|geopolit\w*|chokepoint|maritime|shipping|tanker|canal|suez|panama|"
    r"persian gulf|red sea|middle east|trade route|oil supply|lng|blockade|sanction\w*|territor\w*|"
    r"island\w*|port\w*|state of|problem of|crisis|foreign policy|nato|taiwan|south china sea|corridor)\b",
    re.IGNORECASE,
)
_DOCU_HISTORY_RE = re.compile(
    r"\b(history|battle|war|empire|1764|buxar|king|ancient|crime|heist|scam|fraud|ponzi|"
    r"investigation|mystery|collapse|exposed|case study|geopolitics|country|map|border|"
    r"nation|government|state|economy|inflation|aviation|airline|flight)\b",
    re.IGNORECASE,
)
_PRODUCT_CODE_RE = re.compile(
    r"\b(saas|startup|launch|product|app|iphone|macbook|dashboard|cli|terminal|github|open source|"
    r"code|algorithm|o\(n\)|react|typescript|python|tutorial|pricing|revenue|vs|comparison)\b",
    re.IGNORECASE,
)


def _find_tpl(by_id: dict[str, dict[str, Any]], tid: str) -> dict[str, Any]:
    return by_id.get(tid) or {}


def _rec_from_template(
    tpl: dict[str, Any],
    score: int,
    intent_badge: str,
    why: str,
    fit_summary: str,
    recommended_story_mode: str = "",
) -> dict[str, Any]:
    tech = tpl.get("technical_attributes") or {}
    return {
        "kind": "template",
        "template_id": tpl.get("id"),
        "style_id": tpl.get("style_id") or "",
        "name": tpl.get("name") or tpl.get("id"),
        "engine": tpl.get("engine") or tpl.get("detected_engine") or "hyperframes",
        "engine_label": tpl.get("technology_label") or tpl.get("engine") or "HyperFrames 2D",
        "created_by_label": tpl.get("created_by_label") or "",
        "aspect_ratio": tpl.get("aspect_ratio") or "16:9",
        "story_mode": recommended_story_mode or tpl.get("story_mode") or "tech",
        "voice": tpl.get("voice") or "en-US-AndrewNeural",
        "demo_url": tpl.get("demo_url") or "",
        "card_url": tpl.get("thumbnail_url") or "",
        "match_score": score,
        "intent_badge": intent_badge,
        "why": why,
        "fit_summary": fit_summary,
        "technical_attributes": tech,
    }


def _rec_from_explainer3d(
    style_id: str,
    score: int,
    intent_badge: str,
    why: str,
    fit_summary: str,
    aspect_ratio: str = "16:9",
) -> Optional[dict[str, Any]]:
    st = get_explainer3d_style(style_id)
    if not st:
        return None
    bench = f" ({st['benchmark_handle']})" if st.get("benchmark_handle") else ""
    return {
        "kind": "explainer3d",
        "template_id": f"e3d_{st['id']}",
        "style_id": st["id"],
        "name": f"{st['title']}{bench}",
        "engine": "explainer3d",
        "engine_label": "Three.js 3D",
        "created_by_label": "Powered by Explainer3D (Three.js WebGL)",
        "aspect_ratio": aspect_ratio,
        "story_mode": "tech",
        "voice": "en-US-AndrewNeural",
        "demo_url": "",
        "card_url": st.get("card_url") or "",
        "match_score": score,
        "intent_badge": intent_badge,
        "why": why,
        "fit_summary": fit_summary,
        "technical_attributes": {
            "engine": "explainer3d",
            "engine_label": "Three.js 3D",
            "style_id": st["id"],
            "station": st.get("station_title"),
            "fps": 30,
            "resolution": "1080x1920" if aspect_ratio == "9:16" else "1920x1080",
            "dimension": "True 3D WebGL + Shadows",
            "camera_angle": "Multi-Act 3D Orbital Glide",
            "background": st.get("world_preset") or "gallery-daylight",
            "color_palette": st.get("palette") or [],
            "bgm_db": -14,
            "sfx_enabled": True,
            "audio_profile": f"Neural Voiceover + {st.get('bgm', 'editorial_pulse')} + 14 Foley SFX (-14 LUFS)",
        },
    }


def recommend_templates_for_prompt(
    prompt: str,
    angle: str = "",
    aspect_ratio: str = "16:9",
    all_templates: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Classify user prompt intent and rank the top compatible engines & templates with explanations."""
    text = f"{prompt} {angle}".strip()
    by_id = {t["id"]: t for t in (all_templates or []) if t.get("id")}

    is_char_drama = bool(_CHAR_DRAMA_RE.search(text))
    is_tech = bool(_TECH_ARCH_RE.search(text))
    is_kids = bool(_KIDS_MATH_RE.search(text))
    is_science = bool(_SCIENCE_RE.search(text))
    is_geopolitics = bool(_GEOPOLITICS_MAP_RE.search(text))
    is_docu = bool(_DOCU_HISTORY_RE.search(text))
    is_product = bool(_PRODUCT_CODE_RE.search(text))

    recs: list[dict[str, Any]] = []
    detected_category = "General Explainer"
    guidance = "Pick the engine matched to your visual format below — technical charts use $0 code engines; human acting/fights require AI Character Video."

    if is_char_drama and not is_tech:
        detected_category = "Character Dialogue, Drama & Physical Action"
        guidance = (
            "Your prompt describes human characters talking or fighting. Diagram engines (HyperFrames / Explainroo) "
            "cannot animate real people acting or hitting—use AI Video Characters (Wan 2.2 / fal.ai) for real scenes, "
            "or Explainer3D Cartoon Satire for a $0 stylized stick-figure spoof."
        )
        for tid, sc, badge, why, fit in [
            (
                "ai_multi_character_drama",
                98,
                "Best Match • Real Character Acting",
                "Uses a Character & Art-Style Bible + Image-to-Video keyframe locking so 2–3 people keep consistent faces while arguing and reacting physically.",
                "Multi-character dialogue, debates, conflict & action beats",
            ),
            (
                "fal_cinematic_action_story",
                92,
                "Cloud Pro • Highest Action Realism",
                "Routes scene prompts to Google Veo 3 / Kling v2 for fluid human motion, crowds, punches, and dramatic camera angles.",
                "High-realism political drama, crowd & physical fight scenes",
            ),
        ]:
            if tid in by_id:
                recs.append(_rec_from_template(by_id[tid], sc, badge, why, fit, recommended_story_mode="animated_reel"))
        satire = _rec_from_explainer3d(
            "casually-minimal-doodle",
            82,
            "$0 Code Alternative • Stick Satire",
            "Renders deadpan cartoon stick-figure characters talking & arguing purely in Canvas code with $0 GPU/API cost.",
            "Humorous political commentary / satire without AI video cost",
            aspect_ratio=aspect_ratio,
        )
        if satire:
            recs.append(satire)

    elif is_kids:
        detected_category = "Kids Education, Visual Math & Phonics"
        guidance = "Bright large flashcards, counting visuals, and warm cheerful pacing work best with HyperFrames Kids Studio or Explainroo Sketch."
        if "kids_learning_math_abc" in by_id:
            recs.append(_rec_from_template(
                by_id["kids_learning_math_abc"], 97, "Best Match • Interactive Flashcards",
                "Large colorful equations (1+2=3), ABC phonics, and warm child-friendly typography with gentle BGM.",
                "Math addition, ABCD cards, English speaking practice",
            ))
        if "explainroo_paper_math" in by_id:
            recs.append(_rec_from_template(
                by_id["explainroo_paper_math"], 90, "$0 Sketch Alternative",
                "Hand-drawn Rough.js drawings on warm cream paper paired with MathJax equations & friendly Kokoro voices.",
                "Step-by-step arithmetic & visual proofs",
            ))
        e3d = _rec_from_explainer3d(
            "clean-vector-explainer", 84, "3D Vector Classroom",
            "Crisp sunlit 3D/vector stage with animated shapes and strict anti-overlap text checks.",
            "Interactive kids explainers & puzzles", aspect_ratio=aspect_ratio,
        )
        if e3d:
            recs.append(e3d)

    elif is_tech:
        detected_category = "Technical Architecture & System Design"
        guidance = "System architecture needs zero text hallucinations—use $0 deterministic engines (HyperFrames, Explainer3D @ByteByteGo, or Explainroo Blueprint)."
        if "obsidian_technical_blueprint" in by_id:
            recs.append(_rec_from_template(
                by_id["obsidian_technical_blueprint"], 98, "Best Match • Distributed Craft Flagship",
                "Your verified 8-slide Obsidian Glass template with cyan/emerald architecture diagrams, callouts & Distributed Craft outro.",
                "8-slide backend & distributed systems YouTube breakdowns",
            ))
        e3d = _rec_from_explainer3d(
            "system-arch-iso", 94, "3D Isometric • @ByteByteGo Style",
            "True Three.js isometric servers, glowing request packets, and light whiteboard diagram layout with Readcheck QA.",
            "3D isometric cache/cluster/network flow diagrams", aspect_ratio=aspect_ratio,
        )
        if e3d:
            recs.append(e3d)
        if "explainroo_blueprint_flow" in by_id:
            recs.append(_rec_from_template(
                by_id["explainroo_blueprint_flow"], 87, "Fast Sketch • 60s Instant Video",
                "Auto-generates Rough.js architecture boxes synced to offline Kokoro voice & 1,854 built-in tech icons in 1 click.",
                "Fast 60s technical explainers in English or Hindi",
            ))

    elif is_geopolitics:
        detected_category = "Geopolitics, Global Crises & Regional Maps"
        guidance = "Use dark topographic spotlight maps, relief maps, or strategic 3D corridors so geographic chokepoints, ports, and tensions read with documentary clarity."
        for sid, sc, bdg, why in [
            (
                "spotlight-map-flyover",
                99,
                "Best Match • Topographic Spotlight (@Wendoverproductions)",
                "Dramatic dark topographic terrain with spotlight beams, shipping corridors, and geographic callouts for state & strait crises.",
            ),
            (
                "vox-halftone",
                94,
                "Editorial Relief Map • @Vox",
                "Halftone relief map textures, documentary highlights, and bold editorial annotations for geopolitical issues.",
            ),
            (
                "geopolitics-chokepoint",
                92,
                "3D Chokepoint Globe • @johnnyharris",
                "Rotating 3D geopolitical globe and sea-lane trajectories built for straits, canals, trade & oil/LNG tensions.",
            ),
            (
                "aviation-design-chronicle",
                88,
                "Cinematic 3D Cutaway • @MustardChannel",
                "High-contrast 3D strategic corridor & radar cutaway aesthetic for defense, maritime & aviation documentaries.",
            ),
        ]:
            item = _rec_from_explainer3d(
                sid, sc, bdg, why,
                "Straits, state crises, geopolitical corridors & regional deep dives",
                aspect_ratio=aspect_ratio,
            )
            if item:
                recs.append(item)

    elif is_docu:
        detected_category = "History, Geopolitics & Investigative Documentary"
        guidance = "Use relief maps, evidence boards, or parchment ink sketches so timelines and historical figures read cleanly."
        e3d_vox = _rec_from_explainer3d(
            "vox-halftone", 96, "3D Map & Newspaper Style • @Vox",
            "Halftone highlights, terrain/relief map zooms, and editorial callout annotations purely in Canvas + WebGL.",
            "Historical battles, geopolitics, urban & case-study explainers", aspect_ratio=aspect_ratio,
        )
        if e3d_vox:
            recs.append(e3d_vox)
        e3d_fern = _rec_from_explainer3d(
            "fern-3d-crime-room", 91, "3D Spatial Reconstruction • @fern-tv",
            "Dramatic 3D floor plans & isometric room walkthroughs for crime, scams, or investigative mysteries.",
            "Crime scenes, financial fraud & documentary storytelling", aspect_ratio=aspect_ratio,
        )
        if e3d_fern:
            recs.append(e3d_fern)
        if "paper_drawn_sketch" in by_id:
            recs.append(_rec_from_template(
                by_id["paper_drawn_sketch"], 88, "2D Parchment Ink Sketch",
                "Warm cream paper with fountain-pen charcoal diagrams and bilingual English/Hindi support.",
                "Battle of Buxar / Indian history / narrative essays",
            ))

    elif is_science:
        detected_category = "Science, Cosmos & Hardware Cutaways"
        guidance = "Three.js physical lighting + layered cutaways bring planetary, biological, and microchip concepts to life."
        for sid, sc, bdg, why in [
            ("kurzgesagt-cosmos", 97, "Flat Vector Cosmos • @kurzgesagt", "Signature cosmic palettes, glowing atmospheres, and sweeping camera scales at $0 cost."),
            ("branch-hardware-3d", 91, "3D Cutaway • @BranchEducation", "Step-by-step 3D cross-sections down to microscopic/circuit levels."),
        ]:
            item = _rec_from_explainer3d(sid, sc, bdg, why, "Science, space, hardware & engineering explainers", aspect_ratio=aspect_ratio)
            if item:
                recs.append(item)
        if "explainroo_chalkboard_lecture" in by_id:
            recs.append(_rec_from_template(
                by_id["explainroo_chalkboard_lecture"], 84, "Classroom Chalkboard + MathJax",
                "Chalk sketch aesthetic with crisp mathematical formulas rendered via MathJax.",
                "Physics, formulas & conceptual lectures",
            ))

    elif is_product:
        detected_category = "Product Launches, Code & Comparisons"
        guidance = "Showcase UI cards, terminal diffs, or side-by-side comparisons with crisp kinetic type."
        e3d = _rec_from_explainer3d(
            "saas-spatial-tour", 95, "3D Spatial SaaS Launch",
            "Frosted 3D perspective panels with cursor choreography and live metrics at $0 render cost.",
            "App launches, CLI tools & developer workflows", aspect_ratio=aspect_ratio,
        )
        if e3d:
            recs.append(e3d)
        if "revideo_split_showdown" in by_id:
            recs.append(_rec_from_template(
                by_id["revideo_split_showdown"], 89, "Revideo TS • Split Comparison",
                "Programmatic TypeScript Scene2D split cards built for tool-vs-tool comparisons.",
                "Before/after comparisons & code release breakdowns",
            ))
        if "obsidian_technical_blueprint" in by_id:
            recs.append(_rec_from_template(
                by_id["obsidian_technical_blueprint"], 85, "HyperFrames 8-Slide Breakdown",
                "Clean structured walkthrough for engineering deep dives.",
                "Architecture & developer explainers",
            ))

    else:
        detected_category = "All-Purpose Explainer & Visual Story"
        guidance = "Compare the best-matched 3D style, Obsidian 2D Blueprint, or Fast Whiteboard Sketch for your topic."
        top_e3d = recommend_styles_for_topic(prompt, angle, limit=2)
        if top_e3d:
            first = top_e3d[0]
            e3d = _rec_from_explainer3d(
                first["id"],
                min(96, int(first.get("match_score") or 92)),
                f"3D Match • {first.get('benchmark_handle') or 'Explainer3D'}",
                first.get("why") or first.get("tagline") or "Lit 3D WebGL stage with soft shadows and automated Readcheck QA.",
                ", ".join(first.get("best_for") or []) or "Visual 3D breakdowns with zero text overlap",
                aspect_ratio=aspect_ratio,
            )
            if e3d:
                recs.append(e3d)
        if "obsidian_technical_blueprint" in by_id:
            recs.append(_rec_from_template(
                by_id["obsidian_technical_blueprint"], 89, "HyperFrames Obsidian",
                "Structured 8-slide Obsidian Glass layout with crisp callout cards and audio tail.",
                "Deep dives & structured concept explainers",
            ))
        if "instant_video_sketch_studio" in by_id:
            recs.append(_rec_from_template(
                by_id["instant_video_sketch_studio"], 86, "Fast $0 Sketch • Explainroo",
                "Hand-drawn Rough.js diagrams synced to word timings in under 60s.",
                "Quick 2D whiteboard videos in English or Hindi",
            ))

    return {
        "prompt": prompt,
        "detected_category": detected_category,
        "guidance": guidance,
        "needs_ai_characters": is_char_drama and not is_tech,
        "recommendations": recs[:4],
    }
