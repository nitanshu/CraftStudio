"""Unit & API tests for optional bottom-left / bottom-right Facecam PiP overlay across Podcast-First, Live Dubbing & Render Studio."""
import json
import os
import shutil
import subprocess
import unittest
from unittest.mock import patch

from PIL import Image

from core.config import PROJECTS_DIR, ffprobe_duration
from core.facecam_pip import extract_facecam_mp4, has_video_stream, overlay_facecam_pip
from tests.helpers import client, unique_slug


def _make_av_mp4(path: str, duration_s: float = 4.0, w: int = 320, h: int = 240, color: str = "blue"):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"color=c={color}:s={w}x{h}:r=30:d={duration_s}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration_s}",
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest",
            path,
        ],
        check=True,
        capture_output=True,
    )


class _FakeWhisper:
    def transcribe(self, wav_path, **kwargs):
        return {
            "language": "hi",
            "segments": [
                {"start": 0.0, "end": 2.0, "text": "आज हम Facecam PiP के बारे में बात कर रहे हैं।"},
                {"start": 2.0, "end": 4.0, "text": "यह वीडियो के नीचे दाएँ कोने में दिखता है।"},
            ],
        }


class TestFacecamPiP(unittest.TestCase):
    def test_overlay_facecam_pip_circle_and_rounded(self):
        slug = unique_slug("pip_core")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        try:
            base = os.path.join(pdir, "base.mp4")
            cam_raw = os.path.join(pdir, "cam_raw.mp4")
            cam_sq = os.path.join(pdir, "cam_sq.mp4")
            _make_av_mp4(base, duration_s=3.0, w=640, h=360, color="black")
            _make_av_mp4(cam_raw, duration_s=3.0, w=320, h=240, color="green")
            self.assertTrue(has_video_stream(cam_raw))
            extract_facecam_mp4(cam_raw, cam_sq, max_size=256)
            self.assertTrue(os.path.exists(cam_sq))

            for shape in ("circle", "rounded"):
                out_mp4 = os.path.join(pdir, f"out_{shape}.mp4")
                overlay_facecam_pip(base, cam_sq, out_mp4, shape=shape)
                self.assertTrue(os.path.exists(out_mp4))
                self.assertGreater(os.path.getsize(out_mp4), 4096)
                self.assertAlmostEqual(ffprobe_duration(out_mp4), 3.0, delta=0.4)
                a_codec = subprocess.check_output(
                    ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name", "-of", "csv=p=0", out_mp4],
                    text=True,
                ).strip()
                self.assertEqual(a_codec, "aac")
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_podcast_first_with_video_extracts_facecam_and_skips_trim(self):
        slug = unique_slug("pip_podcast")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        src_av = os.path.join(pdir, "_cam_pod.mp4")
        _make_av_mp4(src_av, duration_s=4.0, w=320, h=240, color="red")
        h = {"X-User-Token": "test_pip_pod_tok"}
        try:
            with patch("tools.auto_captioner._get_whisper", return_value=_FakeWhisper()), patch(
                "core.llm.call_llm", return_value=None
            ):
                with open(src_av, "rb") as vf:
                    r = client.post(
                        "/api/podcast/transcribe-and-plan",
                        headers=h,
                        files={"file": ("pod_cam.mp4", vf, "video/mp4")},
                        data={
                            "topic": "Facecam Podcast Test",
                            "slug": slug,
                            "spoken_language": "hi",
                            "visual_language": "en",
                            "trim_silences": "true",
                        },
                    )
            self.assertEqual(r.status_code, 200, r.text)
            body = r.json()
            self.assertTrue(body["has_facecam"])
            self.assertFalse(body["silence_trimmed"])
            self.assertTrue(os.path.exists(os.path.join(pdir, "facecam", "podcast_facecam.mp4")))
            self.assertTrue(os.path.exists(os.path.join(pdir, "facecam", "seg_0.mp4")))
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_live_dubbing_take_with_facecam_and_mux(self):
        slug = unique_slug("pip_dub")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        h = {"X-User-Token": "test_pip_dub_tok"}
        try:
            with open(os.path.join(pdir, "plan.json"), "w") as f:
                json.dump(
                    {
                        "slug": slug,
                        "topic": "Dub Facecam",
                        "aspectRatio": "16:9",
                        "scenes": [{"id": 1, "clip": "1.mp4", "scene_title": "S1", "narration": "Hello"}],
                    },
                    f,
                )
            _make_av_mp4(os.path.join(pdir, f"{slug}_youtube_16x9.mp4"), duration_s=4.0, w=640, h=360, color="black")
            take_av = os.path.join(pdir, "_take_cam.mp4")
            _make_av_mp4(take_av, duration_s=3.0, w=320, h=240, color="yellow")

            with open(take_av, "rb") as vf:
                r_take = client.post(
                    f"/api/dubbing/{slug}/take",
                    headers=h,
                    files={"file": ("take_cam.mp4", vf, "video/mp4")},
                    data={"start_sec": "0.5", "end_sec": "3.5", "holds_json": "[]"},
                )
            self.assertEqual(r_take.status_code, 200, r_take.text)
            self.assertTrue(r_take.json()["take"]["has_facecam"])

            r_mux = client.post(
                f"/api/dubbing/{slug}/mux",
                headers=h,
                json={"polish_audio": True, "use_bgm": False, "include_facecam": True, "facecam_shape": "circle"},
            )
            self.assertEqual(r_mux.status_code, 200, r_mux.text)
            self.assertTrue(r_mux.json()["facecam_applied"])
            out_dub = os.path.join(pdir, f"{slug}_dubbed_16x9.mp4")
            self.assertTrue(os.path.exists(out_dub))
            self.assertGreater(os.path.getsize(out_dub), 4096)
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_overlay_facecam_pip_bottom_left_default_and_bottom_right(self):
        slug = unique_slug("pip_pos")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        try:
            base = os.path.join(pdir, "base.mp4")
            cam_sq = os.path.join(pdir, "cam_sq.mp4")
            _make_av_mp4(base, duration_s=2.0, w=640, h=360, color="black")
            _make_av_mp4(cam_sq, duration_s=2.0, w=256, h=256, color="lime")

            # Default position must be bottom_left
            out_bl = os.path.join(pdir, "out_bl.mp4")
            overlay_facecam_pip(base, cam_sq, out_bl, shape="circle")
            frame_bl = os.path.join(pdir, "frame_bl.png")
            subprocess.run(["ffmpeg", "-y", "-ss", "0.5", "-i", out_bl, "-frames:v", "1", frame_bl], check=True, capture_output=True)
            img_bl = Image.open(frame_bl).convert("RGB")
            bl_px = img_bl.getpixel((64, 300))
            br_px = img_bl.getpixel((576, 300))
            self.assertGreater(bl_px[1], 150, f"Expected green facecam at bottom-left, got {bl_px}")
            self.assertLess(br_px[1], 40, f"Expected black background at bottom-right, got {br_px}")

            # Explicit bottom_right must place it on the right
            out_br = os.path.join(pdir, "out_br.mp4")
            overlay_facecam_pip(base, cam_sq, out_br, shape="rounded", position="bottom_right")
            frame_br = os.path.join(pdir, "frame_br.png")
            subprocess.run(["ffmpeg", "-y", "-ss", "0.5", "-i", out_br, "-frames:v", "1", frame_br], check=True, capture_output=True)
            img_br = Image.open(frame_br).convert("RGB")
            bl_px2 = img_br.getpixel((64, 300))
            br_px2 = img_br.getpixel((576, 300))
            self.assertLess(bl_px2[1], 40, f"Expected black background at bottom-left, got {bl_px2}")
            self.assertGreater(br_px2[1], 150, f"Expected green facecam at bottom-right, got {br_px2}")
        finally:
            shutil.rmtree(pdir, ignore_errors=True)

    def test_module6_facecam_upload_get_and_delete(self):
        slug = unique_slug("pip_m6")
        pdir = os.path.join(PROJECTS_DIR, slug)
        os.makedirs(pdir, exist_ok=True)
        src_av = os.path.join(pdir, "_cam.mp4")
        _make_av_mp4(src_av, duration_s=2.0, w=320, h=240, color="purple")
        try:
            with open(src_av, "rb") as vf:
                r_up = client.post(f"/api/module6/facecam?slug={slug}", files={"file": ("cam.mp4", vf, "video/mp4")})
            self.assertEqual(r_up.status_code, 200, r_up.text)
            self.assertTrue(r_up.json()["has_facecam"])

            r_get = client.get(f"/api/module6/facecam?slug={slug}")
            self.assertEqual(r_get.status_code, 200)
            self.assertTrue(r_get.json()["has_facecam"])
            self.assertEqual(r_get.json()["source"], "custom")

            r_del = client.delete(f"/api/module6/facecam?slug={slug}")
            self.assertEqual(r_del.status_code, 200)
            self.assertFalse(r_del.json()["has_facecam"])
        finally:
            shutil.rmtree(pdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
