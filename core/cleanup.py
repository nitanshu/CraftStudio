"""Automatic lightweight storage pruning for CraftStudio output directories."""
import os
import shutil

_HEAVY_EXACT_FILES = (
    "_mastered_narration.wav",
    "_synced_narration.wav",
    "_reel_bg.png",
    "_tmp_16_for_9.mp4",
)

_TRANSIENT_PREFIXES = (
    "_card_",
    "_tmp_",
    "_preview_synced_",
)

_TRANSIENT_AUDIO_FILES = (
    "_ambient_bgm.wav",
    "_ui_sfx.wav",
)

_TRANSIENT_DIRS = (
    "hyperframes_build",
    ".hyperframes",
    "qa_frames",
    "_audio_tmp",
    "verify_frames",
)


def _dir_or_file_size(path: str) -> int:
    if os.path.isfile(path):
        try:
            return os.path.getsize(path)
        except OSError:
            return 0
    total = 0
    for root, _, files in os.walk(path):
        for fn in files:
            try:
                total += os.path.getsize(os.path.join(root, fn))
            except OSError:
                pass
    return total


def cleanup_project_intermediates(pdir: str, keep_audio_mp3: bool = True, keep_script_files: bool = True) -> dict:
    """Remove heavy temporary WAVs, frame caches, and build folders after final MP4 export."""
    if not pdir or not os.path.isdir(pdir):
        return {"deleted_paths": 0, "freed_bytes": 0}

    deleted = 0
    freed = 0

    def _rm_file(fp: str) -> None:
        nonlocal deleted, freed
        if os.path.isfile(fp):
            sz = _dir_or_file_size(fp)
            try:
                os.remove(fp)
                deleted += 1
                freed += sz
            except OSError:
                pass

    def _rm_dir(dp: str) -> None:
        nonlocal deleted, freed
        if os.path.isdir(dp):
            sz = _dir_or_file_size(dp)
            try:
                shutil.rmtree(dp, ignore_errors=True)
                deleted += 1
                freed += sz
            except OSError:
                pass

    for fn in _HEAVY_EXACT_FILES:
        _rm_file(os.path.join(pdir, fn))

    for fn in os.listdir(pdir):
        fp = os.path.join(pdir, fn)
        if os.path.isfile(fp) and fn.startswith(_TRANSIENT_PREFIXES) and fn.endswith((".png", ".mp4", ".wav")):
            _rm_file(fp)

    for dname in _TRANSIENT_DIRS:
        _rm_dir(os.path.join(pdir, dname))

    # Audio intermediates: delete giant .wav files while preserving compact .mp3 clips if requested
    adir = os.path.join(pdir, "audio")
    if os.path.isdir(adir):
        for fn in os.listdir(adir):
            fp = os.path.join(adir, fn)
            if fn in _TRANSIENT_AUDIO_FILES or fn.endswith("_adj.wav") or fn.endswith(".wav"):
                _rm_file(fp)
            elif not keep_audio_mp3 and fn.endswith(".mp3"):
                _rm_file(fp)

    # Clips: remove nested build caches and synced preview duplicates once final MP4 exists
    cdir = os.path.join(pdir, "clips")
    if os.path.isdir(cdir):
        for fn in os.listdir(cdir):
            fp = os.path.join(cdir, fn)
            if os.path.isdir(fp) and fn in _TRANSIENT_DIRS:
                _rm_dir(fp)
            elif os.path.isfile(fp) and fn.startswith(_TRANSIENT_PREFIXES):
                _rm_file(fp)

    # Explainroo build dir: keep script.md & scenes.js (<20 KB), purge heavy node_modules/frames/renders
    er_dir = os.path.join(pdir, "explainroo_proj")
    if os.path.isdir(er_dir):
        if keep_script_files:
            for item in os.listdir(er_dir):
                ip = os.path.join(er_dir, item)
                if item in ("script.md", "scenes.js", "plan.json"):
                    continue
                if os.path.isdir(ip):
                    _rm_dir(ip)
                elif item.endswith((".wav", ".png", ".mp4", ".webm")):
                    _rm_file(ip)
        else:
            _rm_dir(er_dir)

    # Nested HyperFrames cache dirs inside showcase project/project_v2 subfolders
    for subproj in ("project", "project_v2"):
        hf_cache = os.path.join(pdir, subproj, ".hyperframes")
        if os.path.isdir(hf_cache):
            _rm_dir(hf_cache)

    return {"deleted_paths": deleted, "freed_bytes": freed, "freed_mb": round(freed / (1024 * 1024), 2)}


def prune_output_storage(output_dir: str) -> dict:
    """Walk all subtrees under output/ and prune temporary intermediates & persistence test leftovers."""
    total_freed = 0
    total_deleted = 0
    if not output_dir or not os.path.isdir(output_dir):
        return {"deleted_paths": 0, "freed_mb": 0.0}

    for sub in ("projects", "instant_video", "automated"):
        sroot = os.path.join(output_dir, sub)
        if not os.path.isdir(sroot):
            continue
        for entry in list(os.listdir(sroot)):
            ep = os.path.join(sroot, entry)
            if not os.path.isdir(ep):
                continue
            if entry.startswith("persistence_check_") or entry.startswith("tmp_"):
                sz = _dir_or_file_size(ep)
                shutil.rmtree(ep, ignore_errors=True)
                total_freed += sz
                total_deleted += 1
                continue
            res = cleanup_project_intermediates(ep)
            total_freed += res["freed_bytes"]
            total_deleted += res["deleted_paths"]

    # Also prune transient build/audio bloat inside direct legacy showcase dirs under output/
    for entry in list(os.listdir(output_dir)):
        if entry in ("projects", "instant_video", "automated"):
            continue
        ep = os.path.join(output_dir, entry)
        if not os.path.isdir(ep):
            continue
        res = cleanup_project_intermediates(ep)
        total_freed += res["freed_bytes"]
        total_deleted += res["deleted_paths"]

    return {"deleted_paths": total_deleted, "freed_mb": round(total_freed / (1024 * 1024), 2)}
