"""
A video that already fits the target size is left alone.

Run from the project folder:  python -m unittest discover -s tests -v
"""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cli
from core.compressor import compress_video
from core.probe import probe_video
from web import server


class SkipSmallVideos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="lada_test_")
        cls.clip = os.path.join(cls.dir, "clip.mp4")
        subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
             "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30",
             "-f", "lavfi", "-i", "sine=frequency=440", "-t", "3",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", cls.clip],
            check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def out_path(self):
        return os.path.join(self.dir, self.id().split(".")[-1] + ".mp4")

    def compress(self, **options):
        out = self.out_path()
        if os.path.exists(out):
            os.remove(out)
        result = compress_video(self.clip, output_path=out, **options)
        return result, out

    def test_small_video_is_not_reencoded(self):
        result, out = self.compress(target_mb=8.0)
        self.assertFalse(os.path.exists(out))
        self.assertEqual(result.output_path, os.path.abspath(self.clip))

    def test_end_time_rounded_by_web_ui_is_not_a_trim(self):
        end = probe_video(self.clip).duration_seconds - 0.004
        _, out = self.compress(target_mb=8.0, start_time=0.0, end_time=end)
        self.assertFalse(os.path.exists(out))

    def test_requested_edits_are_still_applied(self):
        for options in ({"start_time": 1.0}, {"end_time": 1.0},
                        {"mute_audio": True}, {"force_resolution": "240p"}):
            with self.subTest(**options):
                _, out = self.compress(target_mb=8.0, **options)
                self.assertTrue(os.path.exists(out))

    def test_video_over_target_is_compressed(self):
        _, out = self.compress(target_mb=0.1)
        self.assertLess(os.path.getsize(out), os.path.getsize(self.clip))

    def test_cli_direct_mode_reports_skip(self):
        out = self.out_path()
        run = subprocess.run(
            [sys.executable, os.path.join(ROOT, "cli.py"), self.clip, "-s", "8", "-o", out],
            capture_output=True, encoding="utf-8", errors="replace", check=True)
        self.assertIn("[SKIP]", run.stdout)
        self.assertFalse(os.path.exists(out))

    def test_cli_interactive_flow_reports_skip(self):
        out = self.out_path()
        screen = io.StringIO()

        def into_test_folder(**options):
            return compress_video(output_path=out, **options)

        with mock.patch.object(cli, "compress_video", into_test_folder), \
                mock.patch("builtins.input", return_value=""), \
                contextlib.redirect_stdout(screen):
            cli.run_interactive_flow(self.clip, auto_confirm=True)
        self.assertIn("SKIPPED", screen.getvalue())
        self.assertFalse(os.path.exists(out))

    def test_web_studio_downloads_the_original(self):
        client = server.app.test_client()
        with mock.patch.object(server, "get_default_output_dir", lambda: self.dir):
            task = client.post("/api/compress",
                               json={"filepath": self.clip, "target_mb": 8}).get_json()
        events = client.get(f"/api/progress/{task['task_id']}").get_data(as_text=True)
        self.assertIn('"skipped": true', events)
        with client.get(f"/api/download/{task['task_id']}") as download:
            with open(self.clip, "rb") as original:
                self.assertEqual(download.data, original.read())


if __name__ == "__main__":
    unittest.main()
