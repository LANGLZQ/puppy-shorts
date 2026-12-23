"""v1.2 流水线：素材库扫描/匹配/批量队列/真合成。"""
import shutil
import tempfile
import unittest
from pathlib import Path

from shortscore import pipeline
from shortscore.cli import main
from shortscore.core import ShortsError, split_scenes, write_solid_png


class TestPipeline(unittest.TestCase):
    def _library(self, td):
        root = Path(td) / "lib"
        root.mkdir()
        write_solid_png(root / "天空-云朵.png", width=144, height=256)
        write_solid_png(root / "海洋-海浪.png", width=144, height=256)
        (root / "海洋-海浪.txt").write_text("大海 波浪 沙滩", encoding="utf-8")
        (root / "readme.md").write_text("不是素材", encoding="utf-8")
        return root

    def test_scan_and_match(self):
        with tempfile.TemporaryDirectory() as td:
            lib = pipeline.scan_library(self._library(td))
            self.assertEqual(len(lib), 2)
            scenes = split_scenes("天空中有云朵飘过。大海的波浪拍打沙滩。")
            matches = pipeline.match_scenes(scenes, lib)
            self.assertIn("天空", matches[0]["media"])
            self.assertIn("海洋", matches[1]["media"])
            self.assertGreater(matches[0]["score"], 0)
            empty = pipeline.match_scenes(scenes, [])
            self.assertIsNone(empty[0]["media"])
            self.assertIn("纯色", empty[0]["reason"])

    def test_queue_failure_isolation_and_retry(self):
        with tempfile.TemporaryDirectory() as td:
            q = pipeline.BatchQueue(Path(td) / "q.json")
            q.add("选题一", "文案一。", "a.mp4")
            q.add("选题二", "文案二。", "b.mp4")
            with self.assertRaises(ShortsError):
                q.add("空文案", "  ", "c.mp4")
            calls = []

            def fake(item):
                calls.append(item["topic"])
                if item["topic"] == "选题一":
                    raise ShortsError("TTS 端点请求失败（诚实报错）")
                return {"render": {"output": item["out"], "size": 123},
                        "plan": {"scene_count": 1}}

            done = q.run(renderer=fake)
            self.assertEqual([i["status"] for i in done], ["failed", "done"])
            self.assertEqual(q.retry_failed(), 1)
            done2 = q.run(renderer=lambda item: {
                "render": {"output": item["out"], "size": 1},
                "plan": {"scene_count": 1}})
            self.assertEqual(done2[0]["status"], "done")
            # 持久化
            self.assertEqual(len(pipeline.BatchQueue(Path(td) / "q.json").list()), 2)

    @unittest.skipUnless(shutil.which("ffmpeg"), "无 ffmpeg")
    def test_pipeline_real_render_and_cli(self):
        with tempfile.TemporaryDirectory() as td:
            lib = self._library(td)
            out = Path(td) / "out.mp4"
            r = pipeline.pipeline_one("天空中有云朵。大海有波浪。", out,
                                      media_dir=str(lib), width=144, height=256)
            self.assertTrue(Path(r["render"]["output"]).is_file())
            self.assertGreater(r["render"]["size"], 0)
            self.assertEqual(r["library_size"], 2)
            self.assertEqual(main(["library", str(lib)]), 0)
            self.assertEqual(main(["match", "--text", "天空云朵。",
                                   "--media-dir", str(lib)]), 0)
            queue = str(Path(td) / "q.json")
            self.assertEqual(main(["queue-add", "--queue", queue, "--topic", "天空",
                                   "--text", "天空中有云朵。", "--out",
                                   str(Path(td) / "q1.mp4"), "--media-dir", str(lib)]), 0)
            self.assertEqual(main(["queue-list", "--queue", queue]), 0)
            self.assertEqual(main(["queue-run", "--queue", queue,
                                   "--width", "144", "--height", "256"]), 0)


if __name__ == "__main__":
    unittest.main()
