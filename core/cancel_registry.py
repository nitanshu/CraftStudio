"""Thread-safe cooperative task & subprocess cancellation registry for long-running Studio actions."""
import os
import signal
import subprocess
import threading
import time
from contextlib import contextmanager
from typing import Optional

from fastapi import APIRouter, Header
from pydantic import BaseModel

router = APIRouter(tags=["tasks"])

_LOCK = threading.Lock()
_EVENTS: dict[str, threading.Event] = {}
_PROCS: dict[str, list[subprocess.Popen]] = {}
_PROGRESS: dict[str, dict] = {}
_CTX = threading.local()


class TaskCancelledError(RuntimeError):
    """Raised when an active user task or background run is stopped/cancelled."""


def get_current_task() -> Optional[str]:
    """Return the active cancellation key bound to the current thread, if any."""
    return getattr(_CTX, "task_key", None)


def set_current_task(task_key: Optional[str]) -> None:
    """Bind or clear a cancellation key on the current worker thread."""
    _CTX.task_key = task_key


def register_task(task_key: str) -> threading.Event:
    """Create or reset the cancellation event for task_key."""
    with _LOCK:
        ev = threading.Event()
        _EVENTS[task_key] = ev
        _PROCS.setdefault(task_key, [])
        _PROGRESS[task_key] = {
            "pct": 0,
            "done": 0,
            "total": 0,
            "unit": "",
            "stage": "Starting...",
            "remaining_label": "Starting...",
            "eta_sec": None,
            "started_at": time.monotonic(),
        }
        return ev


def set_task_progress(
    *,
    pct: Optional[int] = None,
    done: Optional[int] = None,
    total: Optional[int] = None,
    unit: str = "",
    stage: str = "",
    remaining_label: str = "",
    task_key: Optional[str] = None,
) -> None:
    """Update live percentage & remaining-work progress for the current Studio task."""
    key = task_key or get_current_task()
    if not key:
        return
    now = time.monotonic()
    with _LOCK:
        cur = _PROGRESS.setdefault(
            key,
            {"pct": 0, "done": 0, "total": 0, "unit": "", "stage": "", "remaining_label": "", "eta_sec": None, "started_at": now},
        )
        if total is not None:
            cur["total"] = max(0, int(total))
        if done is not None:
            cur["done"] = max(0, int(done))
        if unit:
            cur["unit"] = unit
        if stage:
            cur["stage"] = stage
        if pct is not None:
            cur["pct"] = max(0, min(100, int(pct)))
        elif cur["total"] > 0:
            cur["pct"] = max(0, min(100, int(round((cur["done"] / cur["total"]) * 100))))

        eta_sec = None
        if cur["total"] > 0 and cur["done"] > 0 and cur["done"] < cur["total"]:
            elapsed = max(0.2, now - float(cur.get("started_at") or now))
            rate = elapsed / cur["done"]
            eta_sec = max(1, int(round(rate * (cur["total"] - cur["done"]))))
        cur["eta_sec"] = eta_sec

        if remaining_label:
            cur["remaining_label"] = remaining_label
        elif cur["total"] > 0:
            left = max(0, cur["total"] - cur["done"])
            u_txt = f" {cur['unit']}" if cur["unit"] else ""
            eta_txt = f" (~{eta_sec}s left)" if eta_sec is not None else ""
            cur["remaining_label"] = f"{left}{u_txt} left{eta_txt}" if left > 0 else "Finishing..."
        else:
            pct_left = max(0, 100 - cur["pct"])
            cur["remaining_label"] = f"{pct_left}% remaining"


def get_task_progress(task_key: str) -> dict:
    with _LOCK:
        cur = _PROGRESS.get(task_key)
        active = task_key in _EVENTS
        if not cur:
            return {"active": active, "pct": 0, "done": 0, "total": 0, "unit": "", "stage": "", "remaining_label": "", "eta_sec": None}
        return {"active": active, **{k: v for k, v in cur.items() if k != "started_at"}}


def clear_task(task_key: Optional[str]) -> None:
    """Remove cancellation state after a task completes or exits."""
    if not task_key:
        return
    with _LOCK:
        _EVENTS.pop(task_key, None)
        _PROCS.pop(task_key, None)
        _PROGRESS.pop(task_key, None)


def is_cancelled(task_key: Optional[str] = None) -> bool:
    """Return True if task_key (or thread-local current task) has been cancelled."""
    key = task_key or get_current_task()
    if not key:
        return False
    with _LOCK:
        ev = _EVENTS.get(key)
        return bool(ev and ev.is_set())


def raise_if_cancelled(task_key: Optional[str] = None) -> None:
    """Raise TaskCancelledError if the active task was stopped by the user."""
    if is_cancelled(task_key):
        raise TaskCancelledError("Stopped by user.")


def register_process(proc: subprocess.Popen, task_key: Optional[str] = None) -> None:
    """Track a running subprocess under task_key so cancelling kills it immediately."""
    key = task_key or get_current_task()
    if not key:
        return
    terminate_now = False
    with _LOCK:
        ev = _EVENTS.get(key)
        if ev and ev.is_set():
            terminate_now = True
        else:
            _PROCS.setdefault(key, []).append(proc)
    if terminate_now:
        _kill_proc(proc)


def unregister_process(proc: subprocess.Popen, task_key: Optional[str] = None) -> None:
    key = task_key or get_current_task()
    if not key:
        return
    with _LOCK:
        arr = _PROCS.get(key)
        if arr and proc in arr:
            arr.remove(proc)


def _kill_proc(proc: subprocess.Popen) -> None:
    """Gracefully terminate, then forcefully kill a Popen process (and its session group if possible)."""
    if proc.poll() is not None:
        return
    try:
        pgid = os.getpgid(proc.pid)
        if pgid and pgid != os.getpgid(0):
            os.killpg(pgid, signal.SIGTERM)
        else:
            proc.terminate()
    except Exception:
        try:
            proc.terminate()
        except Exception:
            pass
    for _ in range(8):
        if proc.poll() is not None:
            return
        time.sleep(0.05)
    try:
        pgid = os.getpgid(proc.pid)
        if pgid and pgid != os.getpgid(0):
            os.killpg(pgid, signal.SIGKILL)
        else:
            proc.kill()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def cancel_task(task_key: str) -> dict:
    """Mark task_key cancelled and kill any registered child subprocesses."""
    killed = 0
    with _LOCK:
        ev = _EVENTS.get(task_key)
        if ev is None:
            ev = threading.Event()
            _EVENTS[task_key] = ev
        ev.set()
        procs = list(_PROCS.get(task_key) or [])
    for p in procs:
        _kill_proc(p)
        killed += 1
    return {"cancelled": task_key, "killed_processes": killed}


def cancel_token_tasks(token: str, prefix: str = "") -> list[str]:
    """Cancel all active task keys matching token (optionally narrowed by prefix)."""
    tok = (token or "default").strip() or "default"
    target_prefix = f"task:{tok}:{prefix}" if prefix else f"task:{tok}:"
    with _LOCK:
        keys = [k for k in _EVENTS.keys() if k.startswith(target_prefix)]
    for k in keys:
        cancel_task(k)
    return keys


@contextmanager
def task_scope(token: Optional[str], task_id: Optional[str], scope_tag: str = ""):
    """Context manager binding an HTTP request's X-Task-Id to the active worker thread."""
    tid = task_id.strip() if isinstance(task_id, str) else ""
    if not tid:
        yield None
        return
    tok = token.strip() if isinstance(token, str) and token.strip() else "default"
    key = f"task:{tok}:{tid}"
    prev = get_current_task()
    register_task(key)
    set_current_task(key)
    try:
        yield key
    finally:
        set_current_task(prev)
        clear_task(key)


def run_cancellable(
    cmd: list[str],
    *,
    cwd: Optional[str] = None,
    env: Optional[dict] = None,
    timeout: Optional[float] = None,
    task_key: Optional[str] = None,
) -> subprocess.CompletedProcess:
    """Run a subprocess in its own session group, polling for cancellation every 0.15s."""
    raise_if_cancelled(task_key)
    if not (task_key or get_current_task()):
        return subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    proc = subprocess.Popen(
        cmd,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    register_process(proc, task_key)
    deadline = (time.monotonic() + float(timeout)) if timeout else None
    stdout_chunks: list[str] = []
    stderr_chunks: list[str] = []
    out_q = [None, None]

    def _drain() -> None:
        out_q[0], out_q[1] = proc.communicate()

    reader = threading.Thread(target=_drain, daemon=True)
    reader.start()
    try:
        while reader.is_alive():
            if is_cancelled(task_key):
                _kill_proc(proc)
                raise TaskCancelledError("Stopped by user.")
            if deadline and time.monotonic() > deadline:
                _kill_proc(proc)
                raise subprocess.TimeoutExpired(cmd, timeout)
            reader.join(0.15)
        raise_if_cancelled(task_key)
        stdout_text = out_q[0] or ""
        stderr_text = out_q[1] or ""
        return subprocess.CompletedProcess(args=cmd, returncode=proc.returncode or 0, stdout=stdout_text, stderr=stderr_text)
    finally:
        unregister_process(proc, task_key)


class CancelTaskReq(BaseModel):
    task_id: str = ""
    scope: str = ""


@router.post("/api/tasks/cancel")
def cancel_active_task(
    req: Optional[CancelTaskReq] = None,
    x_user_token: Optional[str] = Header(default="default"),
    x_task_id: Optional[str] = Header(default=""),
):
    """Cancel an active Studio request or all tasks belonging to the caller's token."""
    tok = (x_user_token or "default").strip() or "default"
    tid = ((req.task_id if req else "") or x_task_id or "").strip()
    if tid and tid.lower() != "all":
        res = cancel_task(f"task:{tok}:{tid}")
        return {"ok": True, **res}
    cancelled = cancel_token_tasks(tok, prefix=(req.scope if req else ""))
    return {"ok": True, "cancelled_all": cancelled}


@router.get("/api/tasks/progress")
def task_progress_status(
    task_id: str = "",
    x_user_token: Optional[str] = Header(default="default"),
    x_task_id: Optional[str] = Header(default=""),
):
    """Return live completion percentage and remaining work for an active Studio task."""
    tok = (x_user_token or "default").strip() or "default"
    tid = (task_id or x_task_id or "").strip()
    if not tid:
        return {"active": False, "pct": 0, "done": 0, "total": 0, "unit": "", "stage": "", "remaining_label": "", "eta_sec": None}
    return get_task_progress(f"task:{tok}:{tid}")
