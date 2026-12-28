"""Unit & API tests for Stop/Cancel controls across Runs, Simple Video, Analyzer, and Studio actions."""
import threading
import time
import unittest
from unittest.mock import patch

from core.cancel_registry import TaskCancelledError, clear_task, is_cancelled, register_task, run_cancellable, set_current_task
from tests.helpers import client


class TestCancelControls(unittest.TestCase):
    def test_subprocess_killed_on_task_cancel(self):
        tkey = "task:cancel_unit_tok:subproc_1"
        register_task(tkey)
        set_current_task(tkey)
        err_box = []

        def _runner():
            try:
                run_cancellable(["python3", "-c", "import time; time.sleep(10)"], timeout=12, task_key=tkey)
            except TaskCancelledError as exc:
                err_box.append(exc)

        th = threading.Thread(target=_runner, daemon=True)
        th.start()
        time.sleep(0.25)
        res = client.post("/api/tasks/cancel", headers={"X-User-Token": "cancel_unit_tok"}, json={"task_id": "subproc_1"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["killed_processes"], 1)
        th.join(timeout=3.0)
        set_current_task(None)
        clear_task(tkey)
        self.assertEqual(len(err_box), 1)

    def test_cancel_automation_job_and_simple_video_run(self):
        h = {"X-User-Token": "cancel_test_tok"}
        gate = threading.Event()

        def _blocking_script(*args, **kwargs):
            for _ in range(30):
                if is_cancelled():
                    raise TaskCancelledError("Stopped")
                time.sleep(0.05)
            raise AssertionError("Expected cancellation")

        with patch("pipeline.automation_runner.module3_script", side_effect=_blocking_script):
            r_job = client.post("/api/jobs/automate", headers=h, json={"topic": "Cancel Test Pipeline", "platform": "youtube"})
            self.assertEqual(r_job.status_code, 200, r_job.text)
            jid = r_job.json()["job"]["id"]
            time.sleep(0.15)
            r_can = client.post(f"/api/jobs/{jid}/cancel", headers=h)
            self.assertEqual(r_can.status_code, 200)
            self.assertEqual(r_can.json()["status"], "cancelled")
            time.sleep(0.2)
            r_get = client.get(f"/api/jobs/{jid}", headers=h)
            self.assertEqual(r_get.json()["status"], "cancelled")

        def _blocking_explainroo(*args, **kwargs):
            log_cb = kwargs.get("log_cb")
            for i in range(40):
                if log_cb:
                    log_cb(f"step {i}", 20 + i)
                time.sleep(0.05)
            return {}

        with patch("instant_video.service.generate_explainroo_video", side_effect=_blocking_explainroo):
            r_s = client.post("/api/simple-video/start", headers=h, json={"topic": "Cancel Test Simple"})
            self.assertEqual(r_s.status_code, 200, r_s.text)
            rid = r_s.json()["run_id"]
            time.sleep(0.15)
            r_sc = client.post(f"/api/simple-video/run/{rid}/cancel", headers=h)
            self.assertEqual(r_sc.status_code, 200)
            self.assertEqual(r_sc.json()["status"], "cancelled")
            r_sg = client.get(f"/api/simple-video/run/{rid}", headers=h)
            self.assertEqual(r_sg.json()["status"], "cancelled")

        _ = gate

    def test_ui_exposes_all_stop_and_cancel_buttons(self):
        import os
        from core.config import BASE_DIR

        src_root = os.path.join(BASE_DIR, "frontend", "src")
        joined = ""
        for root, _, files in os.walk(src_root):
            for fn in files:
                if fn.endswith((".ts", ".tsx")):
                    with open(os.path.join(root, fn), encoding="utf-8") as f:
                        joined += f.read() + "\n"
        for elem_id in (
            "btnStopGlobalTask",
            "btnStopScanAll",
            "btnStopScript",
            "btnStopVoice",
            "btnStopStudioRender",
            "btnStopQa",
            "analyzerCancelBtn",
            "simpleCancelBtn",
            "simpleLiveCancelBtn",
            "cancelAutomationJob",
        ):
            self.assertIn(elem_id, joined)

    def test_task_progress_endpoint(self):
        from core.cancel_registry import set_task_progress

        tkey = "task:prog_test_tok:prog_1"
        register_task(tkey)
        set_current_task(tkey)
        try:
            set_task_progress(done=3, total=6, unit="clips", stage="Rendering clip 4/6", task_key=tkey)
            res = client.get("/api/tasks/progress", headers={"X-User-Token": "prog_test_tok"}, params={"task_id": "prog_1"})
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()
            self.assertTrue(data["active"])
            self.assertEqual(data["pct"], 50)
            self.assertEqual(data["done"], 3)
            self.assertEqual(data["total"], 6)
            self.assertIn("3 clips left", data["remaining_label"])
        finally:
            set_current_task(None)
            clear_task(tkey)


if __name__ == "__main__":
    unittest.main()
