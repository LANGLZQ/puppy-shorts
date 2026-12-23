import shutil, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shortscore.core import (TEMPLATES, ShortsError, build_ffmpeg_cmd, fetch_tts,
                             get_template, make_srt, no_overwrite, plan, render,
                             safe_join, split_scenes, write_silence_wav, write_solid_png)
import shortscore.core as core

class TestScenes(unittest.TestCase):
    def test_split_sentences(self):
        s = split_scenes("第一句。第二句！第三句？")
        self.assertEqual(len(s), 3)
    def test_paragraphs_and_timing(self):
        s = split_scenes("你好世界。\n\n这是第二段，内容稍长一些。")
        self.assertEqual(s[0]["start"], 0)
        self.assertAlmostEqual(s[1]["start"], s[0]["end"])
        self.assertTrue(all(x["duration"] >= 1.8 for x in s))
    def test_long_sentence_split(self):
        s = split_scenes("这是一个很长的句子，" * 8 + "终于结束了。")
        self.assertGreater(len(s), 1)
    def test_empty_raises(self):
        with self.assertRaises(ShortsError): split_scenes("  ")
    def test_srt_format(self):
        srt = make_srt(split_scenes("你好。世界。"))
        self.assertIn("00:00:00,000 -->", srt); self.assertIn("你好。", srt)
    def test_plan(self):
        p = plan("一句。两句。", "product")
        self.assertEqual(p["scene_count"], 2); self.assertEqual(p["template_name"], "产品展示")

class TestTemplates(unittest.TestCase):
    def test_at_least_three(self): self.assertGreaterEqual(len(TEMPLATES), 3)
    def test_vertical_default(self):
        for t in TEMPLATES.values():
            self.assertEqual((t["width"], t["height"]), (1080, 1920))
    def test_unknown_template(self):
        with self.assertRaises(ShortsError): get_template("nope")

class TestPaths(unittest.TestCase):
    def test_safe_join_ok(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(str(safe_join(d, "a/b.mp4")).startswith(str(Path(d).resolve())))
    def test_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ShortsError): safe_join(d, "../evil.mp4")
            with self.assertRaises(ShortsError): safe_join(d, "/etc/passwd")
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.mp4"; p.write_bytes(b"old")
            out = no_overwrite(p)
            self.assertEqual(out.name, "x_1.mp4"); self.assertEqual(p.read_bytes(), b"old")

class TestMediaGen(unittest.TestCase):
    def test_silence_wav(self):
        with tempfile.TemporaryDirectory() as d:
            p = write_silence_wav(Path(d) / "s.wav", 1.0)
            self.assertGreater(p.stat().st_size, 90000)
    def test_solid_png(self):
        with tempfile.TemporaryDirectory() as d:
            p = write_solid_png(Path(d) / "a.png", rgb=(1, 2, 3))
            self.assertEqual(p.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
    def test_tts_bad_endpoint(self):
        with self.assertRaises(ShortsError): fetch_tts("你好", "ftp://x", "o.wav")
    def test_tts_unreachable_honest_error(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ShortsError):
                fetch_tts("你好", "http://127.0.0.1:9/tts", Path(d) / "o.wav", timeout=3)

class TestRender(unittest.TestCase):
    def test_cmd_has_vertical_and_subtitles(self):
        scenes = split_scenes("你好。世界。"); tpl = get_template("knowledge")
        cmd = build_ffmpeg_cmd(scenes, [], Path("o.mp4"), tpl, 1080, 1920, 30,
                               burn=True, srt_path=Path("o.srt"))
        joined = " ".join(cmd)
        self.assertIn("scale=1080:1920", joined); self.assertIn("subtitles=", joined)
        self.assertIn("anullsrc", joined)  # 无配音静音轨
    def test_no_ffmpeg_honest_error(self):
        orig = core.find_ffmpeg; core.find_ffmpeg = lambda: None
        try:
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(ShortsError) as cm:
                    render("你好。", Path(d) / "o.mp4")
                self.assertIn("ffmpeg", str(cm.exception))
                self.assertFalse((Path(d) / "o.mp4").exists())
        finally:
            core.find_ffmpeg = orig
    def test_bad_output_ext(self):
        if not shutil.which("ffmpeg"): self.skipTest("no ffmpeg")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ShortsError): render("你好。", Path(d) / "o.avi")
    @unittest.skipUnless(shutil.which("ffmpeg"), "no ffmpeg")
    def test_real_render_small(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); img = write_solid_png(d / "a.png", rgb=(30, 60, 90))
            r = render("你好世界。这是一条测试短视频。", d / "out.mp4",
                       media=[img], width=360, height=640)
            self.assertGreater(r["size"], 1000); self.assertTrue(Path(r["srt"]).exists())
            self.assertTrue(any("静音轨" in n for n in r["notes"]))

if __name__ == "__main__":
    unittest.main()
