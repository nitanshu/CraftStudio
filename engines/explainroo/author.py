"""Explainroo Storyboard Author (script.md + multi-diagram scenes.js compiler) for CraftStudio."""
import json
import os
import re
from typing import Any, Optional

from core.llm import call_llm

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_VENDOR_ROOT = os.path.join(_BASE_DIR, "vendor")
_SIBLING_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(_BASE_DIR)), "..", "explainroo"))
EXPLAINROO_ROOT = _VENDOR_ROOT if os.path.exists(os.path.join(_VENDOR_ROOT, "bin", "explainroo.js")) else _SIBLING_ROOT
_LUCIDE_JSON = os.path.join(EXPLAINROO_ROOT, "engine", "icons", "lucide.json")
_SAFE_COLORS = ("accent", "blue", "teal", "green", "orange", "purple", "red")
_DEFAULT_ICONS = (
    "layers", "server", "cpu", "database", "network", "zap", "shield-check",
    "activity", "arrow-up", "check", "sparkles", "globe", "lock", "code",
    "git-branch", "clock", "boxes", "file-text", "compass", "flame", "lightbulb",
    "terminal", "cloud", "workflow", "upload", "download", "scroll-text", "bell",
    "shopping-cart", "credit-card", "mail", "chart-line", "history", "search",
)

_ICON_CACHE: Optional[set[str]] = None

_KEYWORD_ICONS = (
    (("client", "user", "browser", "web", "shop", "click", "frontend"), "globe"),
    (("pay", "card", "billing", "order", "cart"), "credit-card"),
    (("db", "database", "sql", "store", "storage", "cache", "log", "kafka", "redis"), "database"),
    (("queue", "stream", "event", "message", "bus", "topic", "pipe"), "workflow"),
    (("server", "broker", "node", "cluster", "shard", "partition", "replica", "machine"), "server"),
    (("cpu", "process", "compute", "worker", "engine", "model", "ai"), "cpu"),
    (("fast", "speed", "scale", "flash", "instant", "live"), "zap"),
    (("fail", "error", "crash", "guard", "lock", "auth", "trust", "safe", "sec"), "shield-check"),
    (("time", "clock", "retain", "history", "replay", "ttl"), "clock"),
    (("metric", "chart", "monitor", "analytics", "track"), "chart-line"),
    (("mail", "email", "notify", "alert"), "mail"),
    (("cloud", "deploy", "edge", "cdn"), "cloud"),
    (("code", "api", "script", "json", "sdk"), "code"),
    (("read", "fetch", "download", "consume", "out"), "download"),
    (("write", "publish", "upload", "ingest", "in"), "upload"),
    (("search", "query", "lookup", "dns", "find"), "search"),
)


def _load_valid_icons() -> set[str]:
    global _ICON_CACHE
    if _ICON_CACHE is not None:
        return _ICON_CACHE
    try:
        if os.path.exists(_LUCIDE_JSON):
            with open(_LUCIDE_JSON) as f:
                data = json.load(f)
            if isinstance(data, dict):
                icon_map = data.get("icons") if isinstance(data.get("icons"), dict) else data
                _ICON_CACHE = set(icon_map.keys())
                return _ICON_CACHE
    except Exception:
        pass
    _ICON_CACHE = set(_DEFAULT_ICONS)
    return _ICON_CACHE


def _safe_icon(name: Optional[str], fallback: str = "cpu", label_hint: str = "") -> str:
    icons = _load_valid_icons()
    cand = re.sub(r"[^a-z0-9-]", "", (name or "").strip().lower())
    if cand and cand in icons and cand not in ("layers", "cpu"):
        return cand
    hint = (label_hint or "").lower()
    for words, ic in _KEYWORD_ICONS:
        if any(w in hint for w in words) and ic in icons:
            return ic
    if cand in icons:
        return cand
    return fallback if fallback in icons else "cpu"


def _clip_phrase(raw: Any, max_len: int = 38) -> str:
    """Trim text at a clean word boundary so annotations never cut mid-word."""
    txt = re.sub(r"\s+", " ", str(raw or "").strip())
    if len(txt) <= max_len:
        return txt
    cut = txt[:max_len].rsplit(" ", 1)[0].strip(" ,;:-")
    return cut or txt[:max_len]


def _unwrap_label(raw: Any, fallback: str = "", max_len: int = 12) -> str:
    """Safely extract text label from dict/list/scalar without ever stringifying dict braces."""
    cur = raw
    while isinstance(cur, (list, tuple)):
        cur = cur[0] if cur else None
    if isinstance(cur, dict):
        for k in ("label", "text", "name", "title", "value", "summary", "point", "takeaway", "heading"):
            if cur.get(k):
                cur = cur[k]
                break
        else:
            cur = fallback
    txt = re.sub(r"\s+", " ", str(cur if cur is not None else fallback).strip())
    if txt.startswith("{") or txt.startswith("["):
        txt = fallback
    return _clip_phrase(txt, max_len=max_len) if txt else fallback


def _safe_color(color: Optional[str], idx: int = 0) -> str:
    c = (color or "").strip().lower()
    if c == "pink":
        return "purple"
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


def _clean_tag(raw: Any, default: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "", str(raw or default)) or default


def _inject_tags_evenly(speech: str, tags: list[str]) -> str:
    """Place missing [#tag] markers sequentially across sentence clauses so visuals unlock in order."""
    out = (speech or "").strip()
    missing = [t for t in tags if f"[#{t}]" not in out]
    if not missing:
        return out
    words = out.split()
    if len(words) < len(missing) + 1:
        return out + " " + " ".join(f"[#{t}]" for t in missing)
    step = max(1, len(words) // (len(missing) + 1))
    offset = 0
    for idx, tag in enumerate(missing):
        pos = min(len(words) - 1, (idx + 1) * step + offset)
        words.insert(pos, f"[#{tag}]")
        offset += 1
    return " ".join(words)


def _unwrap_item(raw: Any, fallback: tuple[str, str, str], tag: str) -> dict:
    """Safely unwrap dict/list/string item specs from LLM output without stringifying dicts."""
    cur = raw
    while isinstance(cur, (list, tuple)):
        cur = cur[0] if cur else None
    if cur is None:
        lbl, ic, col = fallback
        return {"label": lbl, "icon": _safe_icon(ic, ic, lbl), "color": col, "tag": tag}
    return _norm_items([cur], [fallback], tag)[0]


def _norm_items(raw_items: Any, defaults: list[tuple[str, str, str]], prefix: str) -> list[dict]:
    out = []
    src = raw_items if isinstance(raw_items, list) else []
    for i in range(max(len(defaults), min(len(src), 4))):
        if i < len(src):
            it = src[i]
            while isinstance(it, (list, tuple)) and it:
                it = it[0]
            if isinstance(it, dict):
                lbl = str(it.get("label") or it.get("text") or defaults[i % len(defaults)][0])[:24].strip()
                ic = _safe_icon(it.get("icon"), defaults[i % len(defaults)][1], lbl)
                col = _safe_color(it.get("color"), i)
                tag = _clean_tag(it.get("cue_tag"), f"{prefix}{i + 1}")
            else:
                lbl = str(it)[:24].strip()
                ic = _safe_icon(None, defaults[i % len(defaults)][1], lbl)
                col = _safe_color(None, i)
                tag = f"{prefix}{i + 1}"
            out.append({"label": lbl, "icon": ic, "color": col, "tag": tag})
        elif i < len(defaults):
            lbl, ic, col = defaults[i]
            out.append({"label": lbl, "icon": _safe_icon(ic, ic, lbl), "color": col, "tag": f"{prefix}{i + 1}"})
        if len(out) >= len(defaults) and len(src) >= len(defaults):
            break
    return out[:max(2, len(defaults))]


def _compile_scene(sc: dict, idx: int, sc_id: str, title: str, total_scenes: int) -> tuple[str, str]:
    """Compile a rich Explainroo scene into idiomatic script.md section + scenes.js method."""
    kind = str(sc.get("kind") or "steps").strip().lower()
    speech = str(sc.get("speech") or sc.get("narration") or title).strip()
    head_txt = str(sc.get("heading") or sc.get("title") or title).strip()
    is_last = idx == total_scenes - 1
    attrs = "{lead=0.2}" if idx == 0 else ("{hold=1.5}" if is_last else "")
    hdr = f"## {sc_id} {attrs}".strip()

    # 1. Spaghetti problem / messy point-to-point before state
    if kind in ("spaghetti_problem", "messy_web", "before_after"):
        left_items = _norm_items(
            sc.get("left"), [("Clicks", "mouse-pointer-click", "orange"), ("Orders", "shopping-cart", "orange"), ("Updates", "upload", "orange")], f"{sc_id}_l"
        )[:3]
        right_items = _norm_items(
            sc.get("right"), [("Service A", "server", "teal"), ("Alerts", "mail", "teal"), ("Analytics", "chart-line", "teal")], f"{sc_id}_r"
        )[:3]
        tags = [it["tag"] for it in left_items[:3]] + [f"{sc_id}_many", f"{sc_id}_mess"]
        speech = _inject_tags_evenly(speech, tags)
        md = f"{hdr}\n{speech}"
        left_js = ",\n      ".join(f"[{_js_str(it['icon'])}, {_js_str(it['label'])}, {_js_str('#' + it['tag'])}]" for it in left_items)
        right_js = ",\n      ".join(f"[{_js_str(it['icon'])}, {_js_str(it['label'])}]" for it in right_items)
        js = f"""  {sc_id}(s) {{
    const {{ left, top, w, h }} = s.safe;
    const u = Math.min(w, h) / 100;
    s.title({_js_str(head_txt[:42])}, {{ y: top + h * 0.08, size: u * 8.5, at: -1 }});
    const ys = s.col(3, {{ height: h * 0.56, y: top + h * 0.56 }});
    const bw = Math.min(u * 32, w * 0.28);
    const sources = [
      {left_js}
    ];
    sources.forEach(([icon, label, at], i) => {{
      s.box(label, {{ id: `{sc_id}_src_${{i}}`, x: left + w * 0.18, y: ys[i], w: bw, size: u * 5.2, icon, color: 'orange', at }});
    }});
    const targets = [
      {right_js}
    ];
    targets.forEach(([icon, label], i) => {{
      s.box(label, {{ id: `{sc_id}_dst_${{i}}`, x: left + w * 0.82, y: ys[i], w: bw, size: u * 5.2, icon, color: 'teal', at: s.time('#{sc_id}_many') + i * 0.22 }});
    }});
    s.quiet();
    for (let a = 0; a < sources.length; a++) {{
      for (let b = 0; b < targets.length; b++) {{
        s.arrow(`{sc_id}_src_${{a}}`, `{sc_id}_dst_${{b}}`, {{ at: s.time('#{sc_id}_mess') + (a * targets.length + b) * 0.08, color: 'red', width: 2.5, headSize: 12 }});
      }}
    }}
    s.sfx('scribble', s.time('#{sc_id}_mess'), {{ dur: 0.9 }});
  }},"""
        return md, js

    # 2. Central Hub-and-Spoke architecture (inputs -> central hub -> outputs)
    if kind in ("hub_spoke", "central_hub"):
        hub_lbl = str(sc.get("hub_label") or sc.get("center") or title.split()[0] or "Core Hub")[:18]
        hub_icon = _safe_icon(sc.get("hub_icon") or sc.get("icon"), "database", hub_lbl)
        left_items = _norm_items(
            sc.get("left"), [("Producers", "upload", "orange"), ("Clients", "globe", "orange")], f"{sc_id}_p"
        )[:2]
        right_items = _norm_items(
            sc.get("right"), [("Workers", "cpu", "teal"), ("Storage", "database", "teal"), ("Analytics", "chart-line", "teal")], f"{sc_id}_c"
        )[:3]
        left_lbl = str(sc.get("left_label") or "Producers")[:20]
        right_lbl = str(sc.get("right_label") or "Consumers")[:20]
        tags = [f"{sc_id}_hub", f"{sc_id}_in", f"{sc_id}_out"]
        speech = _inject_tags_evenly(speech, tags)
        md = f"{hdr}\n{speech}"
        l_js = ",\n      ".join(f"[{_js_str(it['icon'])}, {_js_str(it['label'])}]" for it in left_items)
        r_js = ",\n      ".join(f"[{_js_str(it['icon'])}, {_js_str(it['label'])}]" for it in right_items)
        js = f"""  {sc_id}(s) {{
    const {{ left, top, w, h }} = s.safe;
    const u = Math.min(w, h) / 100;
    const bw = Math.min(u * 30, w * 0.25);
    const ys2 = s.col(2, {{ height: h * 0.42, y: top + h * 0.56 }});
    const ys3 = s.col(3, {{ height: h * 0.56, y: top + h * 0.56 }});
    s.box({_js_str(hub_lbl)}, {{ id: '{sc_id}_hub', x: s.cx, y: top + h * 0.55, w: u * 26, h: u * 26, size: u * 6.2, icon: {_js_str(hub_icon)}, iconSize: u * 8.5, color: 'accent', at: '#{sc_id}_hub' }});
    const inputs = [
      {l_js}
    ];
    inputs.forEach(([icon, label], i) => {{
      s.box(label, {{ id: `{sc_id}_in_${{i}}`, x: left + w * 0.14, y: ys2[i], w: bw, size: u * 5, icon, color: 'orange', at: s.time('#{sc_id}_in') + i * 0.25 }});
      s.arrow(`{sc_id}_in_${{i}}`, '{sc_id}_hub', {{ at: s.time('#{sc_id}_in') + 0.15 + i * 0.22 }});
    }});
    s.text({_js_str(left_lbl)}, {{ x: left + w * 0.14, y: top + h * 0.06, size: u * 4.5, color: 'muted', at: '#{sc_id}_in' }});
    const outputs = [
      {r_js}
    ];
    outputs.forEach(([icon, label], i) => {{
      s.box(label, {{ id: `{sc_id}_out_${{i}}`, x: left + w * 0.86, y: ys3[i], w: bw, size: u * 5, icon, color: 'teal', at: s.time('#{sc_id}_out') + i * 0.22 }});
      s.arrow('{sc_id}_hub', `{sc_id}_out_${{i}}`, {{ at: s.time('#{sc_id}_out') + 0.15 + i * 0.2 }});
    }});
    s.text({_js_str(right_lbl)}, {{ x: left + w * 0.86, y: top + h * 0.06, size: u * 4.5, color: 'muted', at: '#{sc_id}_out' }});
  }},"""
        return md, js

    # 3. Split Fanout (categories/topics on left fanning out into partitions/shards/lanes on right)
    if kind in ("split_fanout", "fanout_lanes", "sharding"):
        left_items = _norm_items(
            sc.get("left"), [("Stream A", "zap", "accent"), ("Stream B", "layers", "purple")], f"{sc_id}_t"
        )[:2]
        right_items = _norm_items(
            sc.get("right"), [("Partition 0", "server", "blue"), ("Partition 1", "server", "blue"), ("Partition 2", "server", "blue")], f"{sc_id}_n"
        )[:3]
        note_txt = _clip_phrase(sc.get("note") or "Parallel execution across units", max_len=36)
        tags = [f"{sc_id}_l1", f"{sc_id}_l2", f"{sc_id}_fan", f"{sc_id}_end"]
        speech = _inject_tags_evenly(speech, tags)
        md = f"{hdr}\n{speech}"
        r_js = ",\n      ".join(f"[{_js_str(it['icon'])}, {_js_str(it['label'])}, {_js_str(it['color'])}]" for it in right_items)
        js = f"""  {sc_id}(s) {{
    const {{ left, top, w, h }} = s.safe;
    const u = Math.min(w, h) / 100;
    const bwL = Math.min(u * 34, w * 0.30);
    const bwR = Math.min(u * 38, w * 0.34);
    s.box({_js_str(left_items[0]['label'])}, {{ id: '{sc_id}_top0', x: left + w * 0.21, y: top + h * 0.38, w: bwL, size: u * 6, icon: {_js_str(left_items[0]['icon'])}, font: 'mono', color: 'accent', at: '#{sc_id}_l1' }});
    s.box({_js_str(left_items[1]['label'])}, {{ id: '{sc_id}_top1', x: left + w * 0.21, y: top + h * 0.70, w: bwL, size: u * 6, icon: {_js_str(left_items[1]['icon'])}, font: 'mono', color: 'purple', at: '#{sc_id}_l2' }});
    s.text({_js_str(head_txt[:26])}, {{ x: left + w * 0.21, y: top + h * 0.12, size: u * 5.5, color: 'muted', at: 0.2 }});
    const ys = s.col(3, {{ height: h * 0.60, y: top + h * 0.45 }});
    const lanes = [
      {r_js}
    ];
    lanes.forEach(([icon, label, color], i) => {{
      const at = s.time('#{sc_id}_fan') + i * 0.25;
      s.box(label, {{ id: `{sc_id}_lane_${{i}}`, x: left + w * 0.78, y: ys[i], w: bwR, size: u * 5.5, icon, color, at }});
      s.arrow('{sc_id}_top0', `{sc_id}_lane_${{i}}`, {{ at }});
    }});
    s.note({_js_str(note_txt)}, {{ x: s.cx, y: top + h * 0.92, size: u * 4.2, at: '#{sc_id}_end' }});
  }},"""
        return md, js

    # 4. Sequential Cells (append-only log / offset chain / cache slots)
    if kind in ("sequence_cells", "log_offsets"):
        raw_labels = sc.get("cells") or ["0", "1", "2", "3", "4", "5", "6", "7"]
        cells = [_unwrap_label(x, str(i), max_len=11) for i, x in enumerate(raw_labels[:8])]
        if any(len(c) > 4 for c in cells):
            cells = cells[:5]
        while len(cells) < 5:
            cells.append(str(len(cells)))
        is_word_cells = any(len(c) > 3 for c in cells)
        row_label = _clip_phrase(sc.get("row_label") or head_txt, max_len=34)
        footer = _clip_phrase(sc.get("footer") or "Ordered & durable across restarts", max_len=42)
        footer_icon = _safe_icon(sc.get("icon"), "clock", footer)
        tags = [f"{sc_id}_cells", f"{sc_id}_ptr", f"{sc_id}_keep"]
        speech = _inject_tags_evenly(speech, tags)
        md = f"{hdr}\n{speech}"
        cells_js = json.dumps(cells)
        js = f"""  {sc_id}(s) {{
    const {{ left, top, w, h }} = s.safe;
    const u = Math.min(w, h) / 100;
    const y = top + h * 0.43;
    const vals = {cells_js};
    const xs = s.row(vals.length, {{ width: w * 0.88 }});
    const cellW = {'Math.min(u * 21, (w * 0.82) / vals.length)' if is_word_cells else 'Math.min(u * 14, (w * 0.78) / vals.length)'};
    const cellH = {'u * 14' if is_word_cells else 'cellW'};
    const fontSz = {'u * 4.0' if is_word_cells else 'u * 5.5'};
    s.text({_js_str(row_label)}, {{ id: '{sc_id}_ttl', x: left + w * 0.05, y: y - cellH * 1.15, align: 'left', size: u * 5.8, color: 'muted', at: 0.1 }});
    xs.forEach((x, i) => {{
      const last = i === vals.length - 1;
      s.box(vals[i], {{
        id: `{sc_id}_cell_${{i}}`, x, y, w: cellW, h: cellH, size: fontSz, font: 'mono',
        color: last ? 'accent' : 'blue',
        at: last ? '#{sc_id}_ptr' : s.time('#{sc_id}_cells') + i * 0.16,
        sfx: i === 0 || last ? undefined : false,
      }});
    }});
    s.arrow([xs[vals.length - 1], y - cellH * 1.9], [xs[vals.length - 1], y - cellH * 0.62], {{ label: 'new write', labelSide: 'left', at: '#{sc_id}_ptr' }});
    s.box({_js_str(footer)}, {{ id: '{sc_id}_foot', x: s.cx, y: top + h * 0.85, size: u * 5.0, icon: {_js_str(footer_icon)}, color: 'green', at: '#{sc_id}_keep' }});
  }},"""
        return md, js

    # 5. Dual Path (e.g. Live Fast Path vs Batch/Replay Path, Cache Hit vs Miss)
    if kind in ("dual_path", "dual_consumers"):
        raw_c = sc.get("cells") or ["0", "1", "2", "3", "4", "5", "6", "7"]
        cells = [_unwrap_label(x, str(i), max_len=11) for i, x in enumerate(raw_c[:8])]
        if any(len(c) > 4 for c in cells):
            cells = cells[:5]
        while len(cells) < 5:
            cells.append(str(len(cells)))
        is_word_cells = any(len(c) > 3 for c in cells)
        left_p = _unwrap_item(sc.get("left_path"), ("Batch / Replay", "history", "purple"), f"{sc_id}_a")
        right_p = _unwrap_item(sc.get("right_path"), ("Live Fast Path", "zap", "teal"), f"{sc_id}_b")
        tags = [f"{sc_id}_a", f"{sc_id}_b"]
        speech = _inject_tags_evenly(speech, tags)
        md = f"{hdr}\n{speech}"
        cells_js = json.dumps(cells)
        js = f"""  {sc_id}(s) {{
    const {{ left, top, w, h }} = s.safe;
    const u = Math.min(w, h) / 100;
    s.text({_js_str(_clip_phrase(head_txt, 36))}, {{ x: s.cx, y: top + h * 0.10, size: u * 6.2, color: 'accent', at: 0.1 }});
    const vals = {cells_js};
    const xs = s.row(vals.length, {{ width: w * 0.88 }});
    const cellW = {'Math.min(u * 21, (w * 0.82) / vals.length)' if is_word_cells else 'Math.min(u * 13, (w * 0.74) / vals.length)'};
    const cellH = {'u * 13.5' if is_word_cells else 'cellW'};
    const fontSz = {'u * 3.9' if is_word_cells else 'u * 5'};
    const y = top + h * 0.42;
    xs.forEach((x, i) => {{
      s.box(vals[i], {{ id: `{sc_id}_c_${{i}}`, x, y, w: cellW, h: cellH, size: fontSz, font: 'mono', color: i === vals.length - 1 ? 'accent' : 'blue', at: 0.15 + i * 0.08, sfx: i === 0 ? undefined : false }});
    }});
    const bw = Math.min(u * 34, w * 0.36);
    const cy2 = top + h * 0.82;
    s.box({_js_str(left_p['label'])}, {{ id: '{sc_id}_lp', x: left + w * 0.27, y: cy2, w: bw, size: u * 4.8, icon: {_js_str(left_p['icon'])}, color: 'purple', at: '#{sc_id}_a' }});
    s.arrow('{sc_id}_lp', `{sc_id}_c_1`, {{ label: 'replay', labelSide: 'right', at: s.time('#{sc_id}_a') + 0.15 }});
    s.box({_js_str(right_p['label'])}, {{ id: '{sc_id}_rp', x: left + w * 0.73, y: cy2, w: bw, size: u * 4.8, icon: {_js_str(right_p['icon'])}, color: 'teal', at: '#{sc_id}_b' }});
    s.arrow('{sc_id}_rp', `{sc_id}_c_${{vals.length - 1}}`, {{ label: 'live', labelSide: 'left', at: s.time('#{sc_id}_b') + 0.15 }});
  }},"""
        return md, js

    # 6. Cluster Resilience / Node Failure Crossout
    if kind in ("cluster_failover", "brokers", "failover"):
        nodes = _norm_items(
            sc.get("nodes"), [("Node 1", "server", "blue"), ("Node 2", "server", "blue"), ("Node 3", "server", "blue")], f"{sc_id}_nd"
        )[:3]
        replicas = sc.get("replicas") or [["A", "C"], ["A", "B"], ["B", "C"]]
        footer = str(sc.get("footer") or "Data stays safe across healthy nodes")[:48]
        tags = [f"{sc_id}_rep", f"{sc_id}_fail", f"{sc_id}_safe"]
        speech = _inject_tags_evenly(speech, tags)
        md = f"{hdr}\n{speech}"
        n_labels = json.dumps([n["label"] for n in nodes])
        rep_js = json.dumps(replicas[:3])
        js = f"""  {sc_id}(s) {{
    const {{ top, w, h }} = s.safe;
    const u = Math.min(w, h) / 100;
    const xs = s.row(3, {{ width: w * 0.72 }});
    const by = top + h * 0.23;
    const names = {n_labels};
    const copies = {rep_js};
    const bw = Math.min(u * 34, w * 0.26);
    xs.forEach((x, i) => {{
      s.box(names[i], {{ id: `{sc_id}_n_${{i}}`, x, y: by, w: bw, size: u * 5.5, icon: 'server', color: 'blue', at: 0.2 + i * 0.22 }});
      (copies[i] || ['R1', 'R2']).slice(0, 2).forEach((p, j) => {{
        s.box(String(p), {{ id: `{sc_id}_n_${{i}}_r_${{j}}`, x, y: by + u * 21 + j * u * 16, w: u * 20, size: u * 5.5, font: 'mono', color: j === 0 ? 'accent' : 'teal', at: s.time('#{sc_id}_rep') + i * 0.16 + j * 0.08, sfx: i + j === 0 ? undefined : false }});
      }});
    }});
    s.annotate({{ x: xs[1], y: by + u * 13, w: bw + u * 4, h: u * 52 }}, {{ type: 'cross', color: 'red', at: '#{sc_id}_fail' }});
    s.text({_js_str(footer)}, {{ x: s.cx, y: top + h * 0.86, size: u * 5.6, color: 'green', at: '#{sc_id}_safe' }});
  }},"""
        return md, js

    # 7. Trio Icon Lifecycle (3 large circle icons connected sequentially)
    if kind in ("trio_lifecycle", "lifecycle"):
        items = _norm_items(
            sc.get("steps") or sc.get("items"),
            [("Ingest", "upload", "orange"), ("Process", "scroll-text", "accent"), ("Deliver", "download", "teal")],
            f"{sc_id}_tr",
        )[:3]
        tags = [it["tag"] for it in items]
        speech = _inject_tags_evenly(speech, tags)
        md = f"{hdr}\n{speech}"
        it_js = ",\n      ".join(f"[{_js_str(it['icon'])}, {_js_str(it['label'])}, {_js_str(it['color'])}, {_js_str('#' + it['tag'])}]" for it in items)
        js = f"""  {sc_id}(s) {{
    const {{ top, w, h }} = s.safe;
    const u = Math.min(w, h) / 100;
    s.text({_js_str(head_txt[:42])}, {{ y: top + h * 0.15, size: u * 7.5, at: 0.1 }});
    const xs = s.row(3, {{ width: w * 0.72 }});
    const y = top + h * 0.58;
    const items = [
      {it_js}
    ];
    items.forEach(([icon, label, color, at], i) => {{
      s.icon(icon, {{ id: `{sc_id}_ic_${{i}}`, x: xs[i], y, size: u * 16, color, bg: 'circle', label, at }});
      if (i > 0) s.arrow(`{sc_id}_ic_${{i - 1}}`, `{sc_id}_ic_${{i}}`, {{ at: s.time(at) + 0.1 }});
    }});
  }},"""
        return md, js

    # 8. Opening Question hook (format.js)
    if kind == "question":
        icon = _safe_icon(sc.get("icon"), "sparkles", head_txt)
        color = _safe_color(sc.get("color"), 0)
        note = str(sc.get("note") or "").strip()
        speech = _ensure_cue(speech, f"{sc_id}_hook")
        md = f"{hdr}\n{speech}"
        note_lines = ""
        if note and note.lower() not in ("short subtitle", "3-word visual tagline"):
            note_lines = f"\n    const u = unit(s);\n    s.note({_js_str(note[:54])}, {{ x: s.cx, y: s.safe.bottom - u * 8, size: u * 4.8, at: '#{sc_id}_hook' }});"
        js = f"""  {sc_id}(s) {{
    question(s, {_js_str(head_txt)}, {{ icon: {_js_str(icon)}, color: {_js_str(color)} }});{note_lines}
  }},"""
        return md, js

    # 9. Big Number (format.js — only used when an explicit real metric exists)
    if kind == "number":
        try:
            v = float(sc.get("value", 3))
            val_num = int(v) if v.is_integer() else round(v, 1)
        except Exception:
            val_num = 3
        prefix = str(sc.get("prefix") or "")[:6]
        suffix = str(sc.get("suffix") or "")[:18]
        caption = str(sc.get("caption") or "")[:54]
        icon = _safe_icon(sc.get("icon"), "activity", head_txt)
        color = _safe_color(sc.get("color"), idx)
        speech = _ensure_cue(_ensure_cue(speech, f"{sc_id}_num"), f"{sc_id}_ic")
        md = f"{hdr}\n{speech}"
        js = f"""  {sc_id}(s) {{
    heading(s, {_js_str(head_txt)}, {{ at: 0 }});
    bigNumber(s, {val_num}, {{ prefix: {_js_str(prefix)}, suffix: {_js_str(suffix)}, caption: {_js_str(caption)}, at: '#{sc_id}_num', captionAt: '#{sc_id}_num' }});
    const u = unit(s);
    if (!s.portrait) s.icon({_js_str(icon)}, {{ x: s.cx + s.safe.w * 0.30, y: s.cy - u * 4, size: u * 15, color: {_js_str(color)}, at: '#{sc_id}_ic' }});
  }},"""
        return md, js

    # 10. Takeaways recap (format.js)
    if kind == "takeaways":
        raw_b = sc.get("bullets") or sc.get("steps") or []
        norm_b = []
        for b_i, b in enumerate(raw_b[:4]):
            b_txt = _unwrap_label(b, "", max_len=56)
            if not b_txt or re.match(r"^key point \d+$", b_txt, re.I):
                continue
            cue = _clean_tag(b.get("cue_tag") if isinstance(b, dict) else "", f"{sc_id}_t{len(norm_b) + 1}")
            norm_b.append((b_txt, cue))
        if not norm_b:
            clauses = [c.strip() for c in re.split(r"[,.;]+", speech) if len(c.strip().split()) >= 3]
            if not clauses:
                clauses = [head_txt, f"How {title[:24]} works cleanly"]
            for c_i, cl in enumerate(clauses[:3]):
                norm_b.append((_clip_phrase(cl, 46), f"{sc_id}_t{c_i + 1}"))
        speech = _inject_tags_evenly(speech, [f"{sc_id}_sum"] + [c for _, c in norm_b])
        md = f"{hdr}\n{speech}"
        items_js = ",\n      ".join(f"{{ text: {_js_str(t)}, at: '#{c}' }}" for t, c in norm_b)
        js = f"""  {sc_id}(s) {{
    takeaways(s, {_js_str(head_txt)}, [
      {items_js}
    ], {{ at: '#{sc_id}_sum' }});
  }},"""
        return md, js

    # 11. Default multi-step workflow (format.js steps)
    norm_steps = _norm_items(
        sc.get("steps") or sc.get("bullets"),
        [("Input", "upload", "blue"), ("Process", "cpu", "teal"), ("Output", "check", "green")],
        f"{sc_id}_st",
    )[:3]
    speech = _inject_tags_evenly(speech, [st["tag"] for st in norm_steps])
    md = f"{hdr}\n{speech}"
    steps_js = ",\n      ".join(
        f"{{ label: {_js_str(st['label'])}, icon: {_js_str(st['icon'])}, color: {_js_str(st['color'])}, at: '#{st['tag']}' }}"
        for st in norm_steps
    )
    js = f"""  {sc_id}(s) {{
    heading(s, {_js_str(head_txt)}, {{ at: 0 }});
    steps(s, [
      {steps_js}
    ]);
  }},"""
    return md, js


def _compile_storyboard(
    sb: dict,
    topic: str,
    angle: str = "",
    target_seconds: int = 60,
) -> tuple[str, str]:
    """Compile validated Explainroo storyboard JSON into multi-diagram script.md and scenes.js."""
    title = str(sb.get("title") or topic or "Explainer").strip()
    raw_scenes = sb.get("scenes") or []
    if not raw_scenes:
        raise ValueError("Storyboard must include scenes")

    dur = max(30, min(300, int(target_seconds or 60)))
    hook_focus = (angle or "Visual first-principles breakdown").strip()
    per_sec = max(6, round(dur / max(1, len(raw_scenes))))

    md_sections = [
        f"# {title}",
        f"<!-- Topic: {topic or title} | Hook / Focus: {hook_focus} | Length: ~{dur}s ({len(raw_scenes)} scenes) -->",
        "",
    ]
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

        md_part, js_part = _compile_scene(sc, idx, sc_id, title, len(raw_scenes))
        head_clean = re.sub(r"[*]+", "", str(sc.get("heading") or sc.get("title") or title)).strip()
        kind = str(sc.get("kind") or "diagram").strip()
        note_line = (
            f"> Scene Prompt [Topic: {topic or title} | Hook/Focus: {hook_focus} | "
            f"Length: ~{per_sec}s beat / ~{dur}s total | Diagram: {kind}]: {head_clean}"
        )
        hdr_line, _, body_line = md_part.partition("\n")
        md_sections.append(f"{hdr_line}\n{note_line}\n{body_line}")
        md_sections.append("")
        js_methods.append(js_part)

    header = "import { bigNumber, body, heading, question, steps, takeaways, unit } from './format.js';\n\nexport default {"
    scenes_js = header + "\n" + "\n\n".join(js_methods) + "\n};\n"
    script_md = "\n".join(md_sections).strip() + "\n"
    return script_md, scenes_js


_WEAK_BOX_WORDS = {
    "high", "low", "many", "few", "simple", "good", "bad", "more", "less",
    "yes", "no", "fast", "slow", "old", "new", "item", "node", "thing",
    "queries", "data", "step", "part", "intro", "overview", "conclusion",
}


def _storyboard_has_weak_labels(sb: dict) -> bool:
    """Reject LLM storyboards filled with single-word generic adjectives or mirrored left/right filler."""
    scenes = sb.get("scenes") or []
    weak_hits = 0
    total_labels = 0
    for sc in scenes:
        if not isinstance(sc, dict):
            continue
        left_lbls = []
        for it in (sc.get("left") or []):
            txt = str(it.get("label") if isinstance(it, dict) else it or "").strip().lower()
            if txt:
                left_lbls.append(txt)
        right_lbls = []
        for it in (sc.get("right") or []):
            txt = str(it.get("label") if isinstance(it, dict) else it or "").strip().lower()
            if txt:
                right_lbls.append(txt)
        if left_lbls and right_lbls:
            overlap = len(set(left_lbls) & set(right_lbls))
            if overlap >= max(2, min(len(left_lbls), len(right_lbls))):
                return True
        for bucket in ("left", "right", "nodes", "steps"):
            for it in (sc.get(bucket) or []):
                txt = str(it.get("label") if isinstance(it, dict) else it or "").strip().lower()
                if not txt:
                    continue
                total_labels += 1
                words = txt.split()
                if len(words) == 1 and words[0] in _WEAK_BOX_WORDS:
                    weak_hits += 1
    return total_labels >= 6 and weak_hits >= max(3, int(total_labels * 0.3))


def build_explainroo_metadata(
    topic: str,
    angle: str = "",
    target_seconds: int = 60,
    script_md: str = "",
    storyboard: Optional[dict] = None,
) -> dict[str, Any]:
    """Build video description & per-scene prompt summaries containing Topic, Hook/Focus, and Length."""
    dur = max(30, min(300, int(target_seconds or 60)))
    hook_focus = (angle or "Visual first-principles breakdown").strip()
    sc_list = (storyboard or {}).get("scenes") or []
    if not sc_list and script_md:
        for block in re.split(r"(?m)^##\s+", script_md)[1:]:
            lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            if not lines:
                continue
            sid = lines[0].split("{", 1)[0].strip()
            prompt_ln = next((ln[1:].strip() for ln in lines[1:] if ln.startswith(">")), "")
            speech_ln = " ".join(ln for ln in lines[1:] if not ln.startswith(">") and not ln.startswith("<!--"))
            clean_speech = re.sub(r"\[#[^\]]+\]", "", speech_ln).strip()
            sc_list.append({"id": sid, "heading": prompt_ln or sid, "speech": clean_speech})

    n_sc = max(1, len(sc_list))
    per_sec = max(6, round(dur / n_sc))
    length_label = f"~{dur}s ({n_sc} scenes)"

    scene_prompts = []
    bullets = []
    for i, sc in enumerate(sc_list, 1):
        head = re.sub(r"[*]+", "", str(sc.get("heading") or sc.get("title") or sc.get("id") or f"Scene {i}")).strip()
        kind = str(sc.get("kind") or "sketch").strip()
        speech = re.sub(r"\[#[^\]]+\]", "", str(sc.get("speech") or "")).strip()
        if head.startswith("Scene Prompt ["):
            prompt_txt = head
            short_head = head.split("]:", 1)[-1].strip() or f"Scene {i}"
        else:
            short_head = head
            prompt_txt = (
                f"[Topic: {topic} | Hook/Focus: {hook_focus} | Length: ~{per_sec}s beat / {length_label} | Diagram: {kind}] "
                f"{short_head}" + (f" — {speech[:120]}" if speech else "")
            )
        scene_prompts.append({
            "id": i,
            "title": short_head,
            "duration_sec": per_sec,
            "prompt": prompt_txt,
        })
        bullets.append(f"• Scene {i}: {short_head}")

    description = (
        f"Topic: {topic}\n"
        f"Hook / Focus: {hook_focus}\n"
        f"Length: {length_label}\n\n"
        f"Visual breakdown of {topic} focusing on {hook_focus}.\n\n"
        + "\n".join(bullets[:8])
        + "\n\n#VisualExplainer #DistributedCraft"
    )
    return {"youtube_description": description, "scene_prompts": scene_prompts}


def _fallback_storyboard(
    topic: str,
    content: str = "",
    angle: str = "",
    target_seconds: int = 60,
    language: str = "en",
) -> dict:
    """Create a rich, grounded multi-diagram Explainroo storyboard (English or Hindi)."""
    clean_topic = (topic or "Distributed Architecture").strip()
    hook_txt = (angle or "").strip()
    is_hi = str(language or "en").strip().lower().startswith("hi")
    clauses = [
        re.sub(r"\s+", " ", s.strip())
        for s in re.split(r"[.!?\n।]+", (content or "").strip())
        if len(s.strip()) >= 12
    ]
    c1 = clauses[0][:110] if len(clauses) > 0 else (f"{clean_topic} क्लाइंट और प्रोसेस को साफ तरह से अलग रखता है।" if is_hi else f"Understand the core structure of {clean_topic} before choosing defaults.")
    c2 = clauses[1][:110] if len(clauses) > 1 else (f"काम को अलग-अलग लेन में बांटा जाता है ताकि सिस्टम समानांतर काम करे।" if is_hi else f"Each lookup path trades sequential disk locality against flexible query filters.")
    c3 = clauses[2][:110] if len(clauses) > 2 else (f"लोड बढ़ने पर भी रेप्लिका और बैकअप डेटा को सुरक्षित रखते हैं।" if is_hi else f"Balancing read speed with write maintenance overhead keeps latency predictable.")

    vs_match = re.match(r"^(.+?)\s+(?:vs\.?|versus)\s+(.+)$", clean_topic, flags=re.IGNORECASE)
    if vs_match and not is_hi:
        subj_a = vs_match.group(1).strip()[:22]
        subj_b = vs_match.group(2).strip()[:22]
        hook_lead = f" Focus: {hook_txt.rstrip('.')}." if hook_txt else ""
        scenes = [
            {
                "id": "hook",
                "kind": "question",
                "heading": f"{subj_a} vs {subj_b}?",
                "icon": "search",
                "color": "accent",
                "note": (hook_txt or "Physical Row Order vs Separate Pointer Tree")[:54],
                "speech": f"Choosing between {subj_a} and {subj_b} directly impacts read latency and write speed.{hook_lead}",
            },
            {
                "id": "left_path",
                "kind": "trio_lifecycle",
                "heading": f"How *{subj_a}* Works",
                "steps": [
                    {"label": "Primary Key", "icon": "lock", "color": "orange"},
                    {"label": "Physical Sort", "icon": "database", "color": "accent"},
                    {"label": "Fast Range Read", "icon": "zap", "color": "teal"},
                ],
                "speech": f"{subj_a} physically sorts data rows directly on disk along the key order, making range scans super fast.",
            },
            {
                "id": "right_path",
                "kind": "hub_spoke",
                "heading": f"How *{subj_b}* Works",
                "hub_label": subj_b[:14],
                "hub_icon": "git-branch",
                "left_label": "Queries",
                "right_label": "Targets",
                "left": [
                    {"label": "Filter Column", "icon": "search"},
                    {"label": "Sort Column", "icon": "chart-line"},
                ],
                "right": [
                    {"label": "Separate Tree", "icon": "workflow"},
                    {"label": "Row Pointers", "icon": "download"},
                    {"label": "Base Table", "icon": "database"},
                ],
                "speech": f"{subj_b} builds a separate key structure storing pointers back to the main data rows. {c2.rstrip('.')}.",
            },
            {
                "id": "row_layout",
                "kind": "sequence_cells",
                "heading": f"{subj_a} Disk Order",
                "row_label": "Sorted Row Keys",
                "cells": ["101", "102", "103", "104", "105", "106"],
                "footer": f"Only ONE physical order per table • {subj_a}",
                "icon": "database",
                "speech": f"Because rows live in one physical order on disk, a table supports only one {subj_a} path, though {c1.rstrip('.')}.",
            },
            {
                "id": "tradeoffs",
                "kind": "split_fanout",
                "heading": hook_txt[:34] if hook_txt else "Read vs Write Trade-Offs",
                "left": [
                    {"label": subj_a[:18], "icon": "zap"},
                    {"label": subj_b[:18], "icon": "git-branch"},
                ],
                "right": [
                    {"label": "Fast Range Scan", "icon": "search"},
                    {"label": "Multi-Column Fit", "icon": "check"},
                    {"label": "Write Overhead", "icon": "shield-check"},
                ],
                "note": "Combine covering columns to avoid extra lookups",
                "speech": f"{c3.rstrip('.')}. Use {subj_a} for core sequential keys and {subj_b} for varied lookup filters.",
            },
            {
                "id": "summary",
                "kind": "takeaways",
                "heading": f"{clean_topic[:26]} Rules",
                "bullets": [
                    {"label": f"*{subj_a}* sorts disk rows", "text": f"*{subj_a}* sorts data rows physically"},
                    {"label": f"*{subj_b}* adds pointer tree", "text": f"*{subj_b}* stores separate key pointers"},
                    {"label": "*Subscribe* Distributed Craft", "text": "*Balance* reads vs extra write cost"},
                ],
                "speech": f"Match {subj_a} to primary ordered ranges and {subj_b} to flexible queries. Subscribe to Distributed Craft for more!",
            },
        ]
        return {"title": clean_topic, "scenes": scenes}

    if is_hi:
        scenes = [
            {
                "id": "intro",
                "kind": "spaghetti_problem",
                "heading": f"*{clean_topic}* क्यों ज़रूरी है?",
                "left": [
                    {"label": "अनुरोध", "icon": "globe"},
                    {"label": "अपडेट", "icon": "upload"},
                    {"label": "डेटा", "icon": "zap"},
                ],
                "right": [
                    {"label": "सर्विस A", "icon": "server"},
                    {"label": "अलर्ट", "icon": "mail"},
                    {"label": "मॉनिटर", "icon": "chart-line"},
                ],
                "speech": f"{clean_topic} के बिना हर सिस्टम सीधे दूसरे से जुड़ता है, जिससे पूरा ढांचा जटिल और धीमा हो जाता है।",
            },
            {
                "id": "core_hub",
                "kind": "hub_spoke",
                "heading": f"*{clean_topic}* मुख्य ढांचा",
                "hub_label": clean_topic[:14],
                "hub_icon": "database",
                "left_label": "इनपुट",
                "right_label": "आउटपुट",
                "left": [
                    {"label": "यूज़र", "icon": "globe"},
                    {"label": "इनपुट", "icon": "upload"},
                ],
                "right": [
                    {"label": "प्रोसेसर", "icon": "cpu"},
                    {"label": "स्टोरेज", "icon": "database"},
                    {"label": "ट्रैकिंग", "icon": "chart-line"},
                ],
                "speech": f"{clean_topic} बीच में संतुलन बनाता है। {c1.rstrip('.।')} इससे हर हिस्सा अलग-अलग स्केल कर सकता है।",
            },
            {
                "id": "partitions",
                "kind": "split_fanout",
                "heading": "समानांतर प्रवाह",
                "left": [
                    {"label": "मुख्य रास्ता", "icon": "zap"},
                    {"label": "दूसरा रास्ता", "icon": "workflow"},
                ],
                "right": [
                    {"label": "लेन 0", "icon": "server"},
                    {"label": "लेन 1", "icon": "server"},
                    {"label": "लेन 2", "icon": "server"},
                ],
                "note": "कई मशीनों पर तेज़ प्रोसेसिंग",
                "speech": f"एक ही कतार पर दबाव डालने के बजाय {c2.rstrip('.।')}",
            },
            {
                "id": "ordered_log",
                "kind": "sequence_cells",
                "heading": f"{clean_topic} क्रम",
                "row_label": "क्रमबद्ध स्लॉट",
                "cells": ["0", "1", "2", "3", "4", "5", "6"],
                "footer": "सटीक क्रम और तेज़ रीडिंग",
                "icon": "clock",
                "speech": "हर डेटा तय क्रम में जुड़ता है, जिससे पढ़ना और दोबारा चलाना बेहद आसान रहता है।",
            },
            {
                "id": "fault_tolerance",
                "kind": "cluster_failover",
                "heading": "सुरक्षा और बैकअप",
                "nodes": [
                    {"label": "नोड 1", "icon": "server"},
                    {"label": "नोड 2", "icon": "server"},
                    {"label": "नोड 3", "icon": "server"},
                ],
                "replicas": [["S0", "S2"], ["S0", "S1"], ["S1", "S2"]],
                "footer": "एक नोड बंद होने पर भी डेटा सुरक्षित",
                "speech": f"{c3.rstrip('.।')} किसी एक हिस्से में खराबी आने पर भी सिस्टम लगातार चलता रहता है।",
            },
            {
                "id": "summary",
                "kind": "trio_lifecycle",
                "heading": f"*{clean_topic}* का सार",
                "steps": [
                    {"label": "संग्रह", "icon": "upload", "color": "orange"},
                    {"label": "प्रवाह", "icon": "workflow", "color": "accent"},
                    {"label": "भरोसेमंद", "icon": "shield-check", "color": "teal"},
                ],
                "speech": f"संक्षेप में, {clean_topic} काम को व्यवस्थित करता है, रफ्तार बढ़ाता है और सिस्टम को स्थिर रखता है।",
            },
        ]
        return {"title": clean_topic, "scenes": scenes}

    scenes = [
        {
            "id": "intro",
            "kind": "spaghetti_problem",
            "heading": f"Why *{clean_topic}*?",
            "left": [
                {"label": "Requests", "icon": "globe"},
                {"label": "Updates", "icon": "upload"},
                {"label": "Events", "icon": "zap"},
            ],
            "right": [
                {"label": "Service A", "icon": "server"},
                {"label": "Alerts", "icon": "mail"},
                {"label": "Analytics", "icon": "chart-line"},
            ],
            "speech": f"Without {clean_topic}, every upstream app talks directly to every downstream service, creating fragile point-to-point wiring.",
        },
        {
            "id": "core_hub",
            "kind": "hub_spoke",
            "heading": f"Central *{clean_topic}* Backbone",
            "hub_label": clean_topic[:14],
            "hub_icon": "database",
            "left_label": "Inputs",
            "right_label": "Outputs",
            "left": [
                {"label": "Clients", "icon": "globe"},
                {"label": "Producers", "icon": "upload"},
            ],
            "right": [
                {"label": "Workers", "icon": "cpu"},
                {"label": "Storage", "icon": "database"},
                {"label": "Monitors", "icon": "chart-line"},
            ],
            "speech": f"{clean_topic} sits right in the middle. {c1.rstrip('.')}, so neither side breaks when the other changes.",
        },
        {
            "id": "partitions",
            "kind": "split_fanout",
            "heading": "Parallel Routing",
            "left": [
                {"label": "Primary Flow", "icon": "zap"},
                {"label": "Secondary Flow", "icon": "workflow"},
            ],
            "right": [
                {"label": "Lane 0", "icon": "server"},
                {"label": "Lane 1", "icon": "server"},
                {"label": "Lane 2", "icon": "server"},
            ],
            "note": "scales horizontally across machines",
            "speech": f"Instead of one bottleneck queue, {c2.rstrip('.')}, letting multiple machines share throughput cleanly.",
        },
        {
            "id": "ordered_log",
            "kind": "sequence_cells",
            "heading": f"{clean_topic} Sequence",
            "row_label": "Ordered Slots",
            "cells": ["0", "1", "2", "3", "4", "5", "6"],
            "footer": "Deterministic order & fast sequential reads",
            "icon": "clock",
            "speech": f"Every item arrives in a predictable sequence with a clean index, keeping reads fast and replayable later.",
        },
        {
            "id": "fault_tolerance",
            "kind": "cluster_failover",
            "heading": "Fault Tolerance",
            "nodes": [
                {"label": "Node 1", "icon": "server"},
                {"label": "Node 2", "icon": "server"},
                {"label": "Node 3", "icon": "server"},
            ],
            "replicas": [["S0", "S2"], ["S0", "S1"], ["S1", "S2"]],
            "footer": "Zero data loss if a single node goes down",
            "speech": f"{c3.rstrip('.')}. If one node crashes mid-stream, healthy nodes keep serving traffic cleanly.",
        },
        {
            "id": "summary",
            "kind": "trio_lifecycle",
            "heading": f"*{clean_topic}* in 3 Steps",
            "steps": [
                {"label": "Ingest", "icon": "upload", "color": "orange"},
                {"label": "Distribute", "icon": "workflow", "color": "accent"},
                {"label": "Scale Safely", "icon": "shield-check", "color": "teal"},
            ],
            "speech": f"Put together, {clean_topic} cleanly decouples inputs, distributes work in parallel, and stays resilient at scale.",
        },
    ]
    return {"title": clean_topic, "scenes": scenes}


def build_explainroo_files(
    topic: str,
    content: str = "",
    angle: str = "",
    target_seconds: int = 60,
    token: Optional[str] = None,
    language: str = "en",
) -> dict[str, Any]:
    """Generate rich multi-scene (script.md, scenes.js, storyboard) matching Explainroo canvas quality."""
    dur = max(30, min(300, int(target_seconds or 60)))
    scene_count = 5 if dur <= 45 else (6 if dur <= 70 else (7 if dur <= 105 else 8))
    ctx_notes = (content or "").strip()[:3500]
    angle_line = f"Focus angle: {angle}" if angle else ""
    lang = (language or "en").strip().lower()
    lang_names = {"hi": "Hindi (Devanagari script)", "es": "Spanish", "fr": "French", "it": "Italian", "pt-br": "Brazilian Portuguese", "ja": "Japanese", "zh": "Mandarin Chinese"}
    lang_instr = (
        f"- Write every `speech` narration field in natural, conversational {lang_names[lang]} (keep short visual node labels concise and clear)."
        if lang in lang_names
        else ""
    )

    prompt = f"""You are directing an animated Explainroo explainer video (like an engineering chalkboard breakdown).
Design a richly detailed {scene_count}-scene storyboard for:
Topic: "{topic}"
{angle_line}
Target duration: ~{dur} seconds total ({scene_count} distinct scenes, one clear visual idea per scene).
Verified user notes (stay grounded in these concepts; NEVER invent fake metrics):
{ctx_notes or '(Explain the architecture from first principles: problem -> core hub -> internal partitioning/flow -> fault tolerance/recovery -> summary)'}
{lang_instr}

AVAILABLE SCENE KINDS (use at least 4 DIFFERENT kinds across the {scene_count} scenes so the screen constantly evolves!):
1. `spaghetti_problem` — fields: `heading`, `left` (3 items: `label`, `icon`), `right` (3 items: `label`, `icon`), `speech`
2. `hub_spoke` — fields: `heading`, `hub_label`, `hub_icon`, `left_label`, `right_label`, `left` (2 items), `right` (3 items), `speech`
3. `split_fanout` — fields: `heading`, `left` (2 items), `right` (3 items), `note`, `speech`
4. `sequence_cells` — fields: `heading`, `row_label`, `cells` (6-8 short strings), `footer`, `icon`, `speech`
5. `dual_path` — fields: `heading`, `cells` (6-8 strings), `left_path` (`label`,`icon`), `right_path` (`label`,`icon`), `speech`
6. `cluster_failover` — fields: `heading`, `nodes` (3 items), `replicas` ([["P0","P2"],["P0","P1"],["P1","P2"]]), `footer`, `speech`
7. `trio_lifecycle` — fields: `heading`, `steps` (3 items: `label`, `icon`, `color`), `speech`
8. `takeaways` — fields: `heading`, `bullets` (3 items with *one* `*keyword*` in asterisks), `speech`

STRICT QUALITY RULES:
- Return EXACTLY {scene_count} scenes! Never collapse to 3 scenes (`question`/`workflow`/`summary`).
- Pick SPECIFIC, VARIED Lucide icons matching each label (`globe`, `shopping-cart`, `credit-card`, `database`, `server`, `cpu`, `zap`, `clock`, `chart-line`, `mail`, `shield-check`, `upload`, `download`, `workflow`, `lock`, `cloud`, `search`, `history`, `scroll-text`). Do NOT repeat `"layers"`!
- Every box/step/node `label` MUST be a meaningful 2-4 word technical phrase (NEVER single filler words like "High", "Low", "Many", "Few", "Simple", "Queries", and NEVER repeat the same labels on left and right sides!).
- Keep `speech` natural, vivid, 1-2 short sentences per scene (14-24 words).

Return STRICT JSON: {{"title": "...", "scenes": [ ... {scene_count} scene objects ... ]}}"""

    storyboard = None
    raw = call_llm(prompt, json_mode=True, token=token)
    if raw:
        try:
            parsed = json.loads(raw)
            sc_list = parsed.get("scenes") if isinstance(parsed, dict) else None
            # Reject collapsed stubs or weak single-word filler labels so diagram clarity stays high
            if isinstance(sc_list, list) and len(sc_list) >= max(5, scene_count - 1):
                kinds = {str(x.get("kind") or "") for x in sc_list if isinstance(x, dict)}
                if len(kinds) >= 3 and not _storyboard_has_weak_labels(parsed):
                    storyboard = parsed
        except Exception:
            storyboard = None

    if not storyboard:
        storyboard = _fallback_storyboard(topic, content=ctx_notes, angle=angle, target_seconds=dur, language=lang)

    script_md, scenes_js = _compile_storyboard(storyboard, topic, angle=angle, target_seconds=dur)
    meta = build_explainroo_metadata(topic, angle=angle, target_seconds=dur, script_md=script_md, storyboard=storyboard)
    return {
        "storyboard": storyboard,
        "script_md": script_md,
        "scenes_js": scenes_js,
        "youtube_description": meta["youtube_description"],
        "scene_prompts": meta["scene_prompts"],
    }
