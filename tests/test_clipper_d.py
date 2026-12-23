import json, shutil, subprocess, tempfile, unittest
from pathlib import Path
from shortscore.clipper import (analyze, build_clip_cmd, cut_clips, detect_silences,
    export_manifest, fmt_ts, make_title, parse_silence_log, parse_srt, plan_by_silence,
    plan_clips, score_text)
from shortscore.core import ShortsError

def srt(n=20, gap_after=None):
    blocks, t = [], 0.0
    for i in range(n):
        blocks.append(f"{i+1}\n{fmt_ts(t).replace('.', ',')}0 --> {fmt_ts(t+4).replace('.', ',')}0\n"
                      f"第{i}句，为什么这个方法最关键？有3个技巧。")
        t += 4 + (3.0 if gap_after == i else 0.2)
    return "\n\n".join(blocks)

class TestClipperD(unittest.TestCase):
    def test_parse_srt_and_bad_blocks(self):
        cues = parse_srt(srt(3) + "\n\n坏块没有时间")
        self.assertEqual(len(cues), 3); self.assertAlmostEqual(cues[0]["end"], 4.0, places=1)
        self.assertEqual(parse_srt(""), [])
    def test_score_hooks_and_filler_penalty(self):
        good, reasons = score_text("为什么这个秘密方法最关键？有3个技巧！", 20)
        bad, _ = score_text("嗯啊那个就是说嗯啊那个", 20)
        self.assertGreater(good, bad); self.assertTrue(reasons)
        self.assertTrue(0 <= good <= 100)
    def test_make_title_picks_hook_sentence(self):
        title = make_title("今天天气不错。为什么千万别这样做？后面再说。")
        self.assertIn("为什么", title)
        self.assertEqual(make_title(""), "精彩片段")
        self.assertLessEqual(len(make_title("长" * 100)), 28)
    def test_plan_clips_cuts_at_gap_and_ranks(self):
        cues = parse_srt(srt(20, gap_after=9))
        clips = plan_clips(cues, target_len=30, min_len=10, max_len=60, top_n=5)
        self.assertGreaterEqual(len(clips), 2)
        self.assertTrue(all(c["title"] and c["reasons"] for c in clips))
        self.assertEqual(sorted(c["rank"] for c in clips), list(range(1, len(clips)+1)))
        self.assertTrue(all(clips[i]["start"] < clips[i+1]["start"] for i in range(len(clips)-1)))
    def test_plan_clips_top_n_and_errors(self):
        cues = parse_srt(srt(30))
        self.assertLessEqual(len(plan_clips(cues, top_n=2)), 2)
        self.assertRaises(ShortsError, plan_clips, [])
        self.assertRaises(ShortsError, plan_clips, cues, target_len=5, min_len=10)
    def test_silence_log_parse_and_plan_by_silence(self):
        log = "silence_start: 44.5\nsilence_end: 46.0 | silence_duration: 1.5\n"
        self.assertEqual(parse_silence_log(log), [(44.5, 46.0)])
        clips = plan_by_silence(180, [(44.5, 46.0), (95.0, 96.0)], target_len=45)
        self.assertGreaterEqual(len(clips), 3)
        self.assertAlmostEqual(clips[0]["end"], 44.5)  # 在静音点落刀
        self.assertIn("未评分", clips[0]["title"])
        self.assertRaises(ShortsError, plan_by_silence, 0)
    def test_build_clip_cmd_vertical(self):
        cmd = build_clip_cmd("in.mp4", {"start": 10, "duration": 30}, "out.mp4", vertical=True)
        self.assertIn("-ss", cmd); self.assertTrue(any("1080:1920" in c for c in cmd))
        self.assertEqual(cmd[-1], "out.mp4")
    def test_export_manifest_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            clips = plan_clips(parse_srt(srt(12)), top_n=3)
            j, m = export_manifest(clips, "long.mp4", Path(d)/"clips.json", Path(d)/"clips.md")
            data = json.loads(Path(j).read_text(encoding="utf-8"))
            self.assertEqual(data["clip_count"], len(clips)); self.assertIn("非播放量", data["note"])
            self.assertIn("切片清单", Path(m).read_text(encoding="utf-8"))
            j2, _ = export_manifest(clips, "long.mp4", Path(d)/"clips.json")
            self.assertNotEqual(j, j2)
    def test_analyze_srt_and_duration_paths(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"a.srt"; p.write_text(srt(15), encoding="utf-8")
            self.assertTrue(analyze(srt_path=p, top_n=3))
            self.assertTrue(analyze(duration=100, silences=[]))
            self.assertRaises(ShortsError, analyze)
    def test_cut_clips_missing_ffmpeg_or_video(self):
        clips = [{"start": 0, "duration": 2, "title": "x", "score": 1, "rank": 1}]
        self.assertRaises(ShortsError, cut_clips, "/no/such.mp4", clips, "/tmp/x-out")
    @unittest.skipUnless(shutil.which("ffmpeg"), "无 ffmpeg")
    def test_real_cut_and_silence_detect(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d)/"long.mp4"
            # 6秒：前3秒有声正弦，后3秒静音
            subprocess.run(["ffmpeg", "-nostdin", "-y", "-f", "lavfi",
                            "-i", "color=c=blue:s=320x240:r=10:d=6",
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                            "-filter_complex", "[1:a][2:a]concat=n=2:v=0:a=1[a]",
                            "-map", "0:v", "-map", "[a]", "-t", "6",
                            "-c:v", "libx264", "-c:a", "aac", str(src)],
                           capture_output=True, check=True)
            silences = detect_silences(src, min_dur=0.5)
            self.assertTrue(any(s >= 2.5 for s, _ in silences), silences)
            clips = [{"start": 0.0, "duration": 2.0, "title": "真切片段", "score": 80, "rank": 1}]
            done = cut_clips(src, clips, Path(d)/"out")
            self.assertEqual(len(done), 1); self.assertGreater(done[0]["size"], 1000)

if __name__ == "__main__": unittest.main()
