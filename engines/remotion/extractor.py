"""Smart deterministic extractor turning narration/key-points/notes into typed Remotion chart scenes."""
import re
from typing import Any

_MONTH_MULT_RE = re.compile(
    r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b"
    r"[^.\n]{0,45}?(?:(\d+(?:,\d+)*(?:\.\d+)?)\s*(%|×|x)|(?:(\d+(?:\.\d+)?)\s*(?:x|×)|sixfold|fivefold|tenfold))",
    re.IGNORECASE,
)
_WORD_MULT_MAP = {"sixfold": 6.0, "fivefold": 5.0, "tenfold": 10.0, "fourfold": 4.0, "threefold": 3.0}
_NUM_PCT_RE = re.compile(r"(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\s*%")
_LPA_NUM_RE = re.compile(r"(?:₹|Rs\.?\s*)?(\d+(?:\.\d+)?)\s*(?:-\s*(\d+(?:\.\d+)?))?\s*LPA\b", re.IGNORECASE)
_USD_RE = re.compile(r"\$(\d{1,3}(?:,\d{3})*(?:\.\d+)?)")
_PCTL_NUM_RE = re.compile(r"(\d+(?:st|nd|rd|th))\s+percentile[^.\n]{0,35}?(?:at|reaches|to|of|command up to|is)\s*(?:₹)?(\d+(?:\.\d+)?)\s*LPA", re.IGNORECASE)
_SOURCE_RE = re.compile(r"(?:According to|Source:|from|data,?\s+based on|report(?:ed)?(?:\s+by)?)\s+([A-Z][A-Za-z0-9.&/,\s-]{3,42}?)(?:\s+(?:data|report|survey|reveals|shows|underscores|paints|estimates)|\(|,|\.)", re.IGNORECASE)


def _clean_source(text: str) -> str:
    m = re.search(r"\b(MIT NANDA|Indeed India|Glassdoor India|Levels\.fyi India|Scaler and CMR Survey|Scaler & CMR|Stack Overflow|Gartner|McKinsey|RBI|NASSCOM)\b", text, re.IGNORECASE)
    if m:
        yr = re.search(r"\b(Jan(?:uary)?|Feb(?:ruary)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)?\s*20\d{2}\b", text, re.IGNORECASE)
        return f"Source: {m.group(1)}{(' (' + yr.group(0).strip() + ')') if yr else ''}"
    m2 = _SOURCE_RE.search(text)
    if m2:
        cand = m2.group(1).strip(" ,.-")
        if 3 <= len(cand) <= 44:
            return f"Source: {cand}"
    return ""


def _split_sentences(text: str) -> list[str]:
    parts = [s.strip() for s in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if s.strip()]
    return parts


def _detect_currency_range(text: str) -> dict[str, Any] | None:
    low = text.lower()
    lpa_matches = _LPA_NUM_RE.findall(text)
    range_dash = re.search(r"(\d+(?:\.\d+)?)\s*(?:to|-|–)\s*(\d+(?:\.\d+)?)\s*LPA", text, re.IGNORECASE)
    usd_matches = _USD_RE.findall(text)
    pctl_matches = _PCTL_NUM_RE.findall(text)
    median_lpa = re.search(r"median[^.\n]{0,35}?(?:₹)?(\d+(?:\.\d+)?)\s*LPA", text, re.IGNORECASE)

    # Needs explicit salary / range / percentile / currency context
    has_salary_cues = any(k in low for k in ("lpa", "salary", "pay ", "compensation", "glassdoor", "levels.fyi", "percentile", "median"))
    if not has_salary_cues:
        return None
    if not (range_dash or len(lpa_matches) >= 2 or pctl_matches or median_lpa or usd_matches):
        return None

    ranges = []
    if "glassdoor" in low or range_dash:
        g_min = float(range_dash.group(1)) if range_dash else 9.0
        g_max = float(range_dash.group(2)) if range_dash else 16.0
        avg_m = re.search(r"averag(?:e|ing)\s*(?:around|at|near)?\s*(?:₹)?(\d+(?:\.\d+)?)\s*LPA", text, re.IGNORECASE)
        avg_val = float(avg_m.group(1)) if avg_m else round((g_min + g_max) / 2.0, 1)
        ranges.append({
            "title": "Glassdoor India" if "glassdoor" in low else "Entry to Mid Base",
            "meta": _clean_source(text).replace("Source: ", "") or "Base Salary Range",
            "minVal": min(g_min, g_max),
            "maxVal": max(g_min, g_max),
            "rangeHeadline": f"₹{int(g_min) if g_min.is_integer() else g_min}–{int(g_max) if g_max.is_integer() else g_max} LPA",
            "color": "#FBBF24",
            "marker": {"value": avg_val, "label": f"~₹{int(avg_val) if avg_val.is_integer() else avg_val} LPA avg"},
        })

    milestones = []
    for p_lbl, p_val_s in pctl_matches:
        v = float(p_val_s)
        milestones.append({"value": v, "label": f"₹{p_val_s} LPA", "pctLabel": p_lbl})
    if median_lpa:
        mv = float(median_lpa.group(1))
        if not any(abs(m["value"] - mv) < 0.05 for m in milestones):
            milestones.append({"value": mv, "label": f"₹{median_lpa.group(1)} LPA", "pctLabel": "Median"})

    if milestones:
        milestones.sort(key=lambda x: x["value"])
        ranges.append({
            "title": "Levels.fyi India" if "levels" in low else "Total Compensation Distribution",
            "meta": "Total Comp Breakdown",
            "minVal": milestones[0]["value"],
            "maxVal": max(milestones[-1]["value"], milestones[0]["value"] + 5),
            "color": "#38BDF8",
            "gradientTo": "#34D399",
            "milestones": milestones,
        })
    elif not ranges and len(lpa_matches) >= 2:
        vals = sorted({float(a) for a, _ in lpa_matches if a})
        if len(vals) >= 2:
            ranges.append({
                "title": "Compensation Spread",
                "meta": _clean_source(text).replace("Source: ", "") or "Verified Range",
                "minVal": vals[0],
                "maxVal": vals[-1],
                "rangeHeadline": f"₹{vals[0]:g}–{vals[-1]:g} LPA",
                "color": "#38BDF8",
                "gradientTo": "#34D399",
            })

    summary_card = None
    if usd_matches:
        summary_card = {
            "amount": f"${usd_matches[0]}",
            "label": "Overall India Median Total Compensation",
            "badge": _clean_source(text).replace("Source: ", "") or "USD Benchmark",
        }

    if not ranges and not summary_card:
        return None

    top_val = max([r["maxVal"] for r in ranges], default=80.0)
    scale_max = max(20, int(((top_val + 9) // 10) * 10))
    return {
        "unit": "LPA",
        "scaleMax": scale_max,
        "ranges": ranges,
        "summaryCard": summary_card,
    }


def _detect_bar_chart(text: str, kps: list[str]) -> dict[str, Any] | None:
    bars = []
    month_pat = re.compile(r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b", re.IGNORECASE)
    metric_pat = re.compile(r"(\d+(?:,\d+)*(?:\.\d+)?)\s*(%|×|x)(?![A-Za-z])|\b(sixfold|fivefold|tenfold|fourfold|threefold)\b", re.IGNORECASE)
    # Split into tight clause windows so a metric in clause N never bleeds into month N+1.
    clauses = re.split(r"[,;.]|\band\b|\bwhile\b", text)
    for cl in clauses:
        m_mon = month_pat.search(cl)
        m_met = metric_pat.search(cl)
        if not (m_mon and m_met):
            continue
        month = m_mon.group(1).title()
        raw_num = (m_met.group(1) or "").replace(",", "")
        unit = (m_met.group(2) or "").lower()
        word_tok = (m_met.group(3) or "").lower()
        if raw_num:
            n = float(raw_num)
            if unit == "%":
                val = round(1.0 + n / 100.0, 1)
                note = f"(+{m_met.group(1)}%)"
                disp = f"~{int(round(val))}×"
            else:
                val = n
                disp = f"~{int(n) if n.is_integer() else n}×"
                note = "YoY Surge"
        else:
            val = _WORD_MULT_MAP.get(word_tok, 6.0)
            disp = f"{int(val)}×+"
            note = "Sustained"
        if not any(b["label"] == month for b in bars):
            bars.append({"label": month, "value": val, "displayValue": disp, "note": note})

    if len(bars) >= 2:
        max_v = max(b["value"] for b in bars)
        scale = max(10, int(((max_v + 4) // 5) * 5))
        return {
            "maxScale": scale,
            "bars": bars[:5],
            "sourceLabel": _clean_source(text) or "Market Growth Trend",
            "chips": [f"{b['label']}: {b['displayValue']} {b['note']}".strip() for b in bars[:3]],
        }

    # Also detect generic "Item: 65%" or "A = 12x" pairs in key_points
    kp_bars = []
    for kp in kps:
        m_kp = re.match(r"^([A-Za-z0-9 &/-]{2,22})[:\-–]\s*(\d+(?:\.\d+)?)\s*(%|×|x)?", kp)
        if m_kp:
            val = float(m_kp.group(2))
            u = m_kp.group(3) or ""
            kp_bars.append({
                "label": m_kp.group(1).strip(),
                "value": val,
                "displayValue": f"{m_kp.group(2)}{u}",
            })
    if len(kp_bars) >= 2:
        max_v = max(b["value"] for b in kp_bars)
        scale = 100 if max_v <= 100 and any("%" in b["displayValue"] for b in kp_bars) else max(10, int(max_v * 1.25))
        return {"maxScale": scale, "bars": kp_bars[:5], "sourceLabel": _clean_source(text)}
    return None


def _detect_donut_grid(text: str, sents: list[str]) -> dict[str, Any] | None:
    low = text.lower()
    # Spoken percentages like "Sixty percent" -> 60%
    spoken = re.sub(r"\bsixty\s+percent\b", "60%", text, flags=re.IGNORECASE)
    spoken = re.sub(r"\bseventy\s+percent\b", "70%", spoken, flags=re.IGNORECASE)
    spoken = re.sub(r"\beighty\s+percent\b", "80%", spoken, flags=re.IGNORECASE)
    spoken = re.sub(r"\bninety\s+percent\b", "90%", spoken, flags=re.IGNORECASE)
    spoken = re.sub(r"\bfifty\s+percent\b", "50%", spoken, flags=re.IGNORECASE)

    pcts = [float(p.replace(",", "")) for p in _NUM_PCT_RE.findall(spoken)]
    if len(pcts) < 2:
        return None
    donuts = []
    small_callout = None
    for idx, val in enumerate(pcts[:3]):
        if val <= 5.0 and not small_callout and ("penetration" in low or "current" in low or "sitting" in low or "only" in low):
            small_callout = (f"~{int(val) if val.is_integer() else val}%", "current adoption rate")
            continue
        # Find nearest sentence mentioning this percentage for clean caption
        cap = ""
        val_str = f"{int(val) if val.is_integer() else val}%"
        for s in sents:
            s_norm = re.sub(r"\bsixty\s+percent\b", "60%", s, flags=re.IGNORECASE)
            if val_str in s_norm or str(int(val)) in s_norm:
                cap = re.sub(r"^.*?%", "", s_norm, count=1).strip(" ,.-of")
                cap = cap[:88]
                break
        donuts.append({
            "percentage": int(round(val)),
            "caption": cap or f"Share reporting metric #{idx + 1}",
            "color": "#38BDF8" if idx % 2 == 0 else "#34D399",
        })
    if len(donuts) < 2:
        return None
    out: dict[str, Any] = {
        "donuts": donuts[:3],
        "sourceLabel": _clean_source(text),
    }
    if small_callout:
        out["calloutValue"] = small_callout[0]
        out["calloutText"] = small_callout[1]
    return out


def extract_remotion_scene(
    sc: dict[str, Any],
    topic: str,
    idx: int,
    total: int,
    duration_frames: int,
) -> dict[str, Any]:
    """Convert any CraftStudio scene dict into a typed RemotionSceneSpec."""
    title = str(sc.get("title") or sc.get("scene_title") or topic or f"Section {idx + 1}").strip()
    subtitle = str(sc.get("subtitle") or "").strip()
    narration = str(sc.get("narration") or sc.get("caption") or "").strip()
    kps = [
        str(k.get("label") if isinstance(k, dict) else k).strip()
        for k in (sc.get("keyPoints") or sc.get("key_points") or [])
        if str(k.get("label") if isinstance(k, dict) else k).strip()
    ]
    nodes = [
        nd for nd in (sc.get("nodes") or [])
        if isinstance(nd, dict) and str(nd.get("label") or "").strip()
    ]
    arch = str(sc.get("archetype") or "").strip().lower()
    beat_role = sc.get("beat_role")
    badge = f"{idx + 1:02d} / {title.upper()[:28]}"

    # Respect explicit pre-authored visualType + chartData
    if sc.get("visualType") and isinstance(sc.get("chartData"), dict):
        return {
            "id": str(sc.get("id") or f"scene_{idx + 1}"),
            "index": idx,
            "badge": badge,
            "title": title,
            "subtitle": subtitle,
            "visualType": sc["visualType"],
            "durationInFrames": max(30, int(duration_frames)),
            "revealTimes": sc.get("revealTimes") or [],
            "beatRole": beat_role,
            "chartData": sc["chartData"],
        }

    text = f"{title}. {subtitle}. {narration}".strip()
    low = text.lower()
    sents = _split_sentences(narration)

    # 1. Final Outro CTA
    if (idx == total - 1 and total >= 3) or arch == "outro_summary" or beat_role == "close":
        return {
            "id": str(sc.get("id") or f"scene_{idx + 1}"),
            "index": idx,
            "badge": f"{idx + 1:02d} / TAKEAWAYS",
            "title": title,
            "visualType": "outro_cta",
            "durationInFrames": max(30, int(duration_frames)),
            "beatRole": beat_role or "close",
            "chartData": {
                "channelName": "Distributed Craft",
                "tagline": "Deep Systems • Production AI • Real Engineering Numbers",
                "subscribeText": "Subscribe",
                "commentPrompt": sents[0][:110] if sents else "Comment your questions below.",
            },
        }

    # 2. Scene 1 / Hook with Hero Counter
    pct_hits = _NUM_PCT_RE.findall(text)
    if idx == 0 and (pct_hits or any(k in low for k in ("surged", "exploded", "spike", "yoy"))):
        hero_num = int(round(float(pct_hits[0].replace(",", "")))) if pct_hits else 100
        lpa_vals = re.findall(r"(?:₹)?(\d+(?:\.\d+)?)\s*LPA", text, re.IGNORECASE)
        cd: dict[str, Any] = {
            "counterTarget": hero_num,
            "counterPrefix": "+" if "+" in text or hero_num >= 100 else "",
            "counterSuffix": "%",
            "surgeBadge": _clean_source(text).replace("Source: ", "") or "Key Surge",
            "subtitle": sents[0][:95] if sents else title,
        }
        if len(lpa_vals) >= 2:
            cd["contrastLeft"] = {"value": f"₹{lpa_vals[0]} LPA", "label": "Entry / Avg"}
            cd["contrastRight"] = {"value": f"₹{lpa_vals[-1]} LPA", "label": "Top Band"}
        return {
            "id": str(sc.get("id") or "scene_1"),
            "index": idx,
            "badge": "01 / THE HOOK",
            "title": title,
            "visualType": "hero_counter",
            "durationInFrames": max(30, int(duration_frames)),
            "beatRole": beat_role or "hook",
            "chartData": cd,
        }

    # 3. Horizontal Percentile Range Bars (Salary / Currency / Percentiles)
    rb = _detect_currency_range(text)
    if rb:
        return {
            "id": str(sc.get("id") or f"scene_{idx + 1}"),
            "index": idx,
            "badge": badge,
            "title": title,
            "subtitle": _clean_source(text) or subtitle,
            "visualType": "range_bars",
            "durationInFrames": max(30, int(duration_frames)),
            "beatRole": beat_role,
            "chartData": rb,
        }

    # 4. Multi-Percentage Donut Grid
    dg = _detect_donut_grid(text, sents)
    if dg:
        return {
            "id": str(sc.get("id") or f"scene_{idx + 1}"),
            "index": idx,
            "badge": badge,
            "title": title,
            "visualType": "donut_grid",
            "durationInFrames": max(30, int(duration_frames)),
            "beatRole": beat_role,
            "chartData": dg,
        }

    # 5. Vertical Bar Chart (Monthly trend / multiplier series)
    bc = _detect_bar_chart(text, kps)
    if bc:
        return {
            "id": str(sc.get("id") or f"scene_{idx + 1}"),
            "index": idx,
            "badge": badge,
            "title": title,
            "visualType": "bar_chart",
            "durationInFrames": max(30, int(duration_frames)),
            "beatRole": beat_role,
            "chartData": bc,
        }

    # 6. Decision Filter (Boundary / Skip vs Pursue)
    if beat_role == "boundary" or any(k in low for k in ("skip ", "boundary condition", "when not to use", "pursue position", "conversely, pursue")):
        skip_pts = [kp for kp in kps[:3]] or ["Misaligned scope without real engineering ownership", "Unclear production impact"]
        pursue_pts = [s[:90] for s in sents[1:3]] or ["Full production ownership", "Measurable customer ROI"]
        return {
            "id": str(sc.get("id") or f"scene_{idx + 1}"),
            "index": idx,
            "badge": badge,
            "title": title,
            "visualType": "decision_filter",
            "durationInFrames": max(30, int(duration_frames)),
            "beatRole": beat_role,
            "chartData": {
                "skipTitle": "Skip / Avoid",
                "skipPoints": skip_pts,
                "pursueTitle": "Target / Pursue",
                "pursuePoints": pursue_pts,
            },
        }

    # 7. Single Headline Stat Callout (e.g., 95% MIT NANDA failure)
    if pct_hits:
        tags = kps[:3] or [s[:42] for s in sents[1:4]]
        return {
            "id": str(sc.get("id") or f"scene_{idx + 1}"),
            "index": idx,
            "badge": badge,
            "title": title,
            "visualType": "stat_callout",
            "durationInFrames": max(30, int(duration_frames)),
            "beatRole": beat_role,
            "chartData": {
                "statValue": f"{pct_hits[0]}%",
                "statBadge": "KEY STATISTIC",
                "statSubtitle": sents[0][:120] if sents else subtitle,
                "sourceLabel": _clean_source(text),
                "tags": tags,
            },
        }

    # 8. Side-by-Side Comparison Table (genuine opposing comparison)
    if (" vs " in low or "versus" in low or arch == "comparison_split") and not (
        "security" in low and "governance" in low
    ):
        left_col = "Traditional / Baseline"
        right_col = "Target / Modern"
        rows = []
        if len(nodes) >= 2:
            left_col = nodes[0].get("sublabel") or left_col
            right_col = nodes[1].get("sublabel") or right_col
            rows.append({"label": "Comparison", "left": nodes[0]["label"], "right": nodes[1]["label"]})
        for i_k in range(0, len(kps), 2):
            if i_k + 1 < len(kps):
                rows.append({"label": f"Factor {len(rows) + 1}", "left": kps[i_k], "right": kps[i_k + 1]})
        if not rows:
            rows = [{"label": "Focus", "left": kps[0] if kps else "Legacy approach", "right": kps[1] if len(kps) > 1 else "Production outcome"}]
        return {
            "id": str(sc.get("id") or f"scene_{idx + 1}"),
            "index": idx,
            "badge": badge,
            "title": title,
            "subtitle": subtitle,
            "visualType": "comparison_table",
            "durationInFrames": max(30, int(duration_frames)),
            "beatRole": beat_role,
            "chartData": {
                "leftColumnTitle": left_col,
                "rightColumnTitle": right_col,
                "rows": rows[:4],
            },
        }

    # 9. Complementary Security / Cloud / Skill Pillars (+)
    if any(k in low for k in ("security", "governance", "compliance", "skill", "pillar")):
        pillars = [
            {"num": f"0{i + 1}", "title": kp, "desc": ""}
            for i, kp in enumerate(kps[:3])
        ] or [{"num": "01", "title": title, "desc": subtitle or "Core production pillar"}]
        b_left = "Cloud deployment & enterprise security" if "security" in low or "cloud" in low else (kps[0] if kps else title)
        b_right = "Data governance & compliance" if "governance" in low or "compliance" in low else (kps[1] if len(kps) > 1 else "")
        return {
            "id": str(sc.get("id") or f"scene_{idx + 1}"),
            "index": idx,
            "badge": badge,
            "title": title,
            "visualType": "pillars_bridge",
            "durationInFrames": max(30, int(duration_frames)),
            "beatRole": beat_role,
            "chartData": {
                "pillars": pillars,
                "bridgeLeft": b_left,
                "bridgeRight": b_right,
            },
        }

    # 10. Workflow / Architecture Flow
    if arch in ("cluster_hub", "partition_grid", "concept_pill_flow") or any(k in low for k in ("architecture", "bridging", "integration", "client", "pipeline", "api")):
        return {
            "id": str(sc.get("id") or f"scene_{idx + 1}"),
            "index": idx,
            "badge": badge,
            "title": title,
            "subtitle": subtitle or (sents[0][:100] if sents else ""),
            "visualType": "arch_flow",
            "durationInFrames": max(30, int(duration_frames)),
            "beatRole": beat_role,
            "chartData": {
                "nodes": nodes[:4] or [{"label": kp, "sublabel": "Component"} for kp in kps[:4]],
                "barrierChips": kps[:3] or ["Integration", "Governance", "Production"],
            },
        }

    # 11. Animated Key Points Cards fallback
    return {
        "id": str(sc.get("id") or f"scene_{idx + 1}"),
        "index": idx,
        "badge": badge,
        "title": title,
        "subtitle": subtitle or (sents[0][:100] if sents else ""),
        "visualType": "key_points_grid",
        "durationInFrames": max(30, int(duration_frames)),
        "beatRole": beat_role,
        "chartData": {
            "items": kps[:6] or [title],
            "callout": str(sc.get("callout") or "").strip(),
        },
    }


def build_remotion_props(normalized_spec: dict[str, Any]) -> dict[str, Any]:
    """Build complete RemotionRenderProps JSON from normalized CraftStudio scene spec."""
    fps = int(normalized_spec.get("fps") or 30)
    width = int(normalized_spec.get("width") or 1920)
    height = int(normalized_spec.get("height") or 1080)
    raw_scenes = normalized_spec.get("scenes") or []
    topic = str(normalized_spec.get("title") or "Explainer").strip()

    rem_scenes = []
    total_frames = 0
    for idx, sc in enumerate(raw_scenes):
        dur_sec = max(1.5, float(sc.get("durationSec") or sc.get("duration") or 6.0))
        dur_frames = max(45, int(round(dur_sec * fps)))
        rem_scenes.append(extract_remotion_scene(sc, topic, idx, len(raw_scenes), dur_frames))
        total_frames += dur_frames

    # Adjust final scene so totalFrames matches audio totalDurationSec exactly
    spec_dur = float(normalized_spec.get("durationSec") or 0.0)
    if spec_dur > 0 and rem_scenes:
        target_frames = max(45, int(round(spec_dur * fps)))
        diff = target_frames - total_frames
        if abs(diff) <= fps * 3 and rem_scenes[-1]["durationInFrames"] + diff >= 45:
            rem_scenes[-1]["durationInFrames"] += diff
            total_frames = target_frames

    return {
        "title": topic,
        "channelName": "Distributed Craft",
        "width": width,
        "height": height,
        "fps": fps,
        "totalFrames": max(45, total_frames),
        "audioFile": str(normalized_spec.get("audioFile") or "") or None,
        "logoFile": "distributed_craft_logo.png",
        "showWatermark": normalized_spec.get("showWatermark", True) is not False,
        "scenes": rem_scenes,
    }
