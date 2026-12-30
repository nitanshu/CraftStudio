"""Smart Prompt -> Engine & Template Advisor for CraftStudio."""
import re
from typing import Any

from pydantic import BaseModel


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
_DOCU_HISTORY_RE = re.compile(
    r"\b(strait|hormuz|hormones|geopolit\w*|chokepoint|maritime|shipping|tanker|canal|suez|panama|"
    r"persian gulf|red sea|middle east|trade route|oil supply|lng|blockade|sanction\w*|territor\w*|"
    r"history|battle|war|empire|1764|buxar|king|ancient|crime|heist|scam|fraud|ponzi|"
    r"investigation|mystery|collapse|exposed|case study|country|map|border|crisis|state of|problem of|"
    r"nation|government|economy|inflation|aviation|airline|flight)\b",
    re.IGNORECASE,
)
_DATA_CAREER_RE = re.compile(
    r"\b(salary|salaries|pay|compensation|ctc|lpa|percentile|median|range bar|bar chart|donut|"
    r"survey|benchmark|yoy|surge|exploded|job market|jobs|hiring|career|fde|forward deployed|"
    r"roi|adoption|market share|valuation|revenue|funding|income|stats|statistics|growth rate|"
    r"indias?\s+median|glassdoor|levels\.fyi|indeed)\b|[₹$]\s*\d+|\d+(?:,\d{3})*\s*%",
    re.IGNORECASE,
)
_PRODUCT_CODE_RE = re.compile(
    r"\b(saas|startup|launch|product|app|iphone|macbook|dashboard|cli|terminal|github|open source|"
    r"code|algorithm|o\(n\)|react|typescript|python|tutorial|pricing|revenue|vs|comparison)\b",
    re.IGNORECASE,
)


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


def recommend_templates_for_prompt(
    prompt: str,
    angle: str = "",
    aspect_ratio: str = "16:9",
    all_templates: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Classify user prompt & recommend the best matching CraftStudio engines and templates."""
    from templates_library.templates import BUILTIN_TEMPLATES, detect_template_tech

    text = f"{prompt or ''} {angle or ''}".strip()
    by_id: dict[str, dict[str, Any]] = {}
    for bt in BUILTIN_TEMPLATES:
        if bt.get("id"):
            by_id[bt["id"]] = detect_template_tech(bt)
    for t in (all_templates or []):
        if t.get("id"):
            by_id[t["id"]] = t

    is_char_drama = bool(_CHAR_DRAMA_RE.search(text))
    is_tech = bool(_TECH_ARCH_RE.search(text))
    is_kids = bool(_KIDS_MATH_RE.search(text))
    is_science = bool(_SCIENCE_RE.search(text))
    is_docu = bool(_DOCU_HISTORY_RE.search(text))
    is_data_career = bool(_DATA_CAREER_RE.search(text))
    is_product = bool(_PRODUCT_CODE_RE.search(text))

    recs: list[dict[str, Any]] = []
    detected_category = "General Explainer"
    guidance = "Pick the engine matched to your visual format below — technical & educational videos use $0 code engines; human action/characters use cloud AI video."

    if is_char_drama and not is_tech and not is_data_career:
        detected_category = "Character Dialogue, Drama & Physical Action"
        guidance = (
            "Your prompt describes human characters talking or acting. Diagram engines (HyperFrames / Explainroo) "
            "cannot animate real people acting—use Cloud AI Video (`fal.ai`) for multi-character dialogue and motion scenes."
        )
        for tid, sc, badge, why, fit in [
            (
                "ai_multi_character_drama",
                98,
                "Best Match • Real Character Acting",
                "Uses a Character & Art-Style Bible + Image-to-Video keyframe locking via fal.ai (Veo 3 / Kling) so characters stay consistent across action shots.",
                "Multi-character dialogue, debates, conflict & action beats",
            ),
            (
                "fal_cinematic_action_story",
                93,
                "Cloud Pro • Highest Action Realism",
                "Routes scene prompts to Google Veo 3 / Kling v2 for fluid human motion, crowds, and dramatic camera angles.",
                "High-realism political drama, crowd & physical fight scenes",
            ),
        ]:
            if tid in by_id:
                recs.append(_rec_from_template(by_id[tid], sc, badge, why, fit, recommended_story_mode="animated_reel"))
        if "paper_drawn_sketch" in by_id:
            recs.append(_rec_from_template(
                by_id["paper_drawn_sketch"], 84, "$0 Sketch Commentary",
                "Warm parchment ink editorial slides synced cleanly to voiceover with zero GPU/API cost.",
                "Political commentary or narrative essays at $0 cost",
            ))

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

    elif is_data_career:
        detected_category = "Data Story, Salary Breakdown, Benchmarks & Surveys"
        guidance = (
            "Data-heavy topics with percentages, salary ranges, hiring surges, and comparisons look dramatically better "
            "in Remotion Data Studio — it renders animated vertical bar charts, donut progress grids, shared-axis horizontal "
            "range bars, live counters, and decision tables at $0 cost instead of plain HyperFrames boxes."
        )
        if "remotion_data_story_studio" in by_id:
            recs.append(_rec_from_template(
                by_id["remotion_data_story_studio"],
                98,
                "Best Match • Interactive Data Charts (Remotion)",
                "Renders animated bar charts, donut progress grids, shared-axis horizontal range bars, counters & comparison tables synced frame-by-frame to your voiceover.",
                "Salaries, job market surges, surveys, benchmarks & data stories",
            ))
        if "revideo_motion_cards" in by_id:
            recs.append(_rec_from_template(
                by_id["revideo_motion_cards"],
                87,
                "Kinetic Alternative • Revideo TS",
                "Programmatic Scene2D cards with clean typographic motion for quick highlights.",
                "Fast metric cards & compact comparisons",
            ))
        if "obsidian_technical_blueprint" in by_id:
            recs.append(_rec_from_template(
                by_id["obsidian_technical_blueprint"],
                80,
                "Structured Diagram Alternative • HyperFrames",
                "Dark Obsidian diagram layout if you primarily need architecture node flows.",
                "Workflow & system architecture sections",
            ))

    elif is_tech:
        detected_category = "Technical Architecture & System Design"
        guidance = "System architecture needs zero text hallucinations—use $0 deterministic engines (HyperFrames, Revideo, or Explainroo Blueprint)."
        if "obsidian_technical_blueprint" in by_id:
            recs.append(_rec_from_template(
                by_id["obsidian_technical_blueprint"], 98, "Best Match • Distributed Craft Flagship",
                "Verified Obsidian Glass template with cyan/emerald architecture diagrams, callouts & clean outro.",
                "Backend & distributed systems YouTube breakdowns",
            ))
        if "isometric_3d_failover_pro" in by_id:
            recs.append(_rec_from_template(
                by_id["isometric_3d_failover_pro"], 91, "2.5D Isometric Architecture",
                "High-contrast isometric node meshes showing sharding, quorum failover & animated packet bursts.",
                "Distributed cluster topology & packet flow",
            ))
        if "explainroo_blueprint_flow" in by_id:
            recs.append(_rec_from_template(
                by_id["explainroo_blueprint_flow"], 87, "Fast Sketch • 60s Instant Video",
                "Auto-generates Rough.js architecture boxes synced to offline Kokoro voice & 1,854 built-in tech icons in 1 click.",
                "Fast 60s technical explainers in English or Hindi",
            ))

    elif is_docu:
        detected_category = "History, Geopolitics & Documentary Essays"
        guidance = "Use parchment ink sketches or structured editorial slides so timelines, locations, and stakes read cleanly."
        if "paper_drawn_sketch" in by_id:
            recs.append(_rec_from_template(
                by_id["paper_drawn_sketch"], 95, "Best Match • Documentary Ink Sketch",
                "Warm cream parchment with fountain-pen charcoal diagrams, clear historical/geopolitical labels & English/Hindi voiceover.",
                "Geopolitics, historical battles, chokepoints & documentary essays",
            ))
        if "obsidian_technical_blueprint" in by_id:
            recs.append(_rec_from_template(
                by_id["obsidian_technical_blueprint"], 89, "Structured Breakdown • HyperFrames",
                "Clean multi-slide editorial layout for cause-and-effect timelines, key figures, and economic impacts.",
                "Case studies, policy breakdowns & strategic explainers",
            ))
        if "instant_video_sketch_studio" in by_id:
            recs.append(_rec_from_template(
                by_id["instant_video_sketch_studio"], 86, "Fast $0 Sketch • Instant Video",
                "Hand-drawn Rough.js diagrams synced to word timings in under 60s.",
                "Quick 2D whiteboard explainers in English or Hindi",
            ))

    elif is_science:
        detected_category = "Science, Formulas & Conceptual Explainers"
        guidance = "Structured visual diagrams paired with chalkboard MathJax formulas or HyperFrames slides keep concepts clear."
        if "explainroo_chalkboard_lecture" in by_id:
            recs.append(_rec_from_template(
                by_id["explainroo_chalkboard_lecture"], 94, "Best Match • Classroom Chalkboard + MathJax",
                "Chalk sketch aesthetic with crisp mathematical formulas rendered via MathJax.",
                "Physics, formulas & conceptual lectures",
            ))
        if "obsidian_technical_blueprint" in by_id:
            recs.append(_rec_from_template(
                by_id["obsidian_technical_blueprint"], 89, "HyperFrames Vector Slides",
                "Structured visual breakdown with high-contrast callout cards.",
                "Science & engineering deep dives",
            ))

    elif is_product:
        detected_category = "Product Launches, Code & Comparisons"
        guidance = "Showcase data charts, benchmarks, or side-by-side comparisons with React motion graphics in Remotion, Revideo, or HyperFrames."
        if "remotion_data_story_studio" in by_id:
            recs.append(_rec_from_template(
                by_id["remotion_data_story_studio"], 96, "Best Match • Remotion Charts & Comparisons",
                "Animated counters, bar charts, comparison tables, and clean developer UI built with Remotion React/TypeScript.",
                "Product benchmarks, pricing/revenue breakdowns & comparisons",
            ))
        if "revideo_split_showdown" in by_id:
            recs.append(_rec_from_template(
                by_id["revideo_split_showdown"], 91, "Revideo TS Split Comparison",
                "Programmatic TypeScript Scene2D split cards built for tool-vs-tool comparisons.",
                "Before/after comparisons & code release breakdowns",
            ))
        if "obsidian_technical_blueprint" in by_id:
            recs.append(_rec_from_template(
                by_id["obsidian_technical_blueprint"], 88, "HyperFrames Slide Breakdown",
                "Clean structured walkthrough for engineering & developer tools.",
                "Architecture & developer explainers",
            ))

    else:
        detected_category = "All-Purpose Explainer & Visual Story"
        guidance = "Compare top distinct looks below — Remotion Data Studio, HyperFrames Obsidian, or Fast Whiteboard Sketch."
        if "remotion_data_story_studio" in by_id:
            recs.append(_rec_from_template(
                by_id["remotion_data_story_studio"], 95, "Flagship • Remotion Charts & Motion Graphics",
                "Interactive bar charts, donut grids, range bars, counters & structured visual cards at $0 cost.",
                "Modern data explainers, benchmarks & rich motion graphics",
            ))
        if "obsidian_technical_blueprint" in by_id:
            recs.append(_rec_from_template(
                by_id["obsidian_technical_blueprint"], 91, "HyperFrames Obsidian Diagrams",
                "Verified Obsidian Glass layout with clean architecture cards and audio tail.",
                "Deep dives & structured concept explainers",
            ))
        if "isometric_3d_failover_pro" in by_id:
            recs.append(_rec_from_template(
                by_id["isometric_3d_failover_pro"], 88, "2.5D Isometric Mesh",
                "Perspective node flows and structured system callouts at $0 cost.",
                "Visual breakdowns with clean diagrams",
            ))
        if "instant_video_sketch_studio" in by_id:
            recs.append(_rec_from_template(
                by_id["instant_video_sketch_studio"], 86, "Fast $0 Sketch • Instant Video",
                "Hand-drawn Rough.js diagrams synced to word timings in under 60s.",
                "Quick 2D whiteboard videos in English or Hindi",
            ))

    return {
        "prompt": prompt,
        "detected_category": detected_category,
        "guidance": guidance,
        "needs_ai_characters": is_char_drama and not is_tech and not is_data_career,
        "recommendations": recs[:4],
    }
