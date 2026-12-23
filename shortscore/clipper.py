"""长视频自动切片（v1.1 D组）：字幕/静音点分析切分、精彩片段评分、
高光标题生成、切片清单导出、ffmpeg 命令生成/真切。
学 autoclip / OpusClip / auto-editor 公开思路自写，纯标准库+ffmpeg，无广告。
诚实标注：评分是字幕文本规则（关键词/问句/数字/语速/停顿），不是大模型
语义理解、更不预测播放量；无字幕时只能按静音点/等长切；不做人脸跟踪
重构图、不做语音转写（需自备 SRT 或外部 ASR）。真切需系统 ffmpeg。
"""
from __future__ import annotations
import json, re, shutil, subprocess
from pathlib import Path
from .core import ShortsError, no_overwrite

_TS = re.compile(r"(\d+):(\d\d):(\d\d)[,.](\d{1,3})\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d{1,3})")
HOOK_WORDS = ("为什么", "怎么", "如何", "秘密", "真相", "千万别", "竟然", "居然",
              "最", "第一", "必看", "注意", "关键", "方法", "技巧", "误区",
              "why", "how", "secret", "never", "best", "mistake")
EMOTION_WORDS = ("太", "真的", "震惊", "厉害", "崩溃", "笑", "哭", "爱", "恨", "!")
FILLER = ("嗯", "啊", "那个", "就是说", "um", "uh")

def _sec(h, m, s, ms): return int(h)*3600 + int(m)*60 + int(s) + int(ms.ljust(3, "0"))/1000
def fmt_ts(sec):
    sec = max(0.0, float(sec)); h, rem = divmod(sec, 3600); m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:05.2f}"

def parse_srt(text):
    """解析 SRT → [{start,end,text}]，坏块跳过，按开始时间排序。"""
    cues = []
    for block in re.split(r"\n\s*\n", (text or "").replace("\r\n", "\n")):
        m = _TS.search(block)
        if not m: continue
        body = " ".join(ln.strip() for ln in block[m.end():].splitlines() if ln.strip())
        body = re.sub(r"<[^>]+>", "", body).strip()
        start, end = _sec(*m.groups()[:4]), _sec(*m.groups()[4:])
        if end > start and body: cues.append({"start": start, "end": end, "text": body})
    return sorted(cues, key=lambda c: c["start"])

def parse_silence_log(text):
    """解析 ffmpeg silencedetect stderr → [(start,end)] 静音段。"""
    starts = [float(x) for x in re.findall(r"silence_start:\s*([\d.]+)", text or "")]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([\d.]+)", text or "")]
    return [(s, e) for s, e in zip(starts, ends) if e > s]

def detect_silences(video, noise_db=-35, min_dur=0.6, ffmpeg=None, runner=subprocess.run):
    """真跑 ffmpeg silencedetect。无 ffmpeg 诚实报错，不假装分析过。"""
    exe = ffmpeg or shutil.which("ffmpeg")
    if not exe: raise ShortsError("未找到 ffmpeg，无法做静音检测；请先安装 ffmpeg（见 README）")
    if not Path(video).is_file(): raise ShortsError(f"视频不存在：{video}")
    r = runner([exe, "-nostdin", "-i", str(video), "-af",
                f"silencedetect=noise={noise_db}dB:d={min_dur}", "-f", "null", "-"],
               capture_output=True, text=True, timeout=600)
    return parse_silence_log(r.stderr or "")

def score_text(text, duration):
    """精彩度 0-100 规则评分 + 理由清单（排序用，非播放量预测）。"""
    t = text or ""; reasons, score = [], 30.0
    hooks = [w for w in HOOK_WORDS if w.lower() in t.lower()]
    if hooks: score += min(25, 8*len(hooks)); reasons.append(f"钩子词×{len(hooks)}({','.join(hooks[:3])})")
    if "?" in t or "？" in t: score += 10; reasons.append("问句开场")
    if re.search(r"\d", t): score += 8; reasons.append("含数字/数据")
    emo = sum(t.count(w) for w in EMOTION_WORDS)
    if emo: score += min(12, 3*emo); reasons.append(f"情绪词×{emo}")
    fillers = sum(t.lower().count(w) for w in FILLER)
    if fillers: score -= min(15, 3*fillers); reasons.append(f"口头禅×{fillers}扣分")
    if duration > 0:
        cps = len(t) / duration
        if 2.5 <= cps <= 7: score += 10; reasons.append(f"语速适中{cps:.1f}字/秒")
        elif cps < 1.2: score -= 10; reasons.append("语速过慢/停顿多")
        elif cps > 10: score -= 5; reasons.append("语速过快难跟上")
    if 15 <= duration <= 60: score += 5; reasons.append("时长适切短视频")
    return max(0.0, min(100.0, round(score, 1))), reasons

def make_title(text, max_len=28):
    """高光标题：取最有钩子的一句，截断加省略；规则生成，非 AI 文案。"""
    sentences = [s.strip(" ，,。！!？?") for s in re.split(r"[。！!？?\n]", text or "") if s.strip()]
    if not sentences: return "精彩片段"
    def rank(s):
        return (sum(w.lower() in s.lower() for w in HOOK_WORDS) * 10
                + (5 if re.search(r"\d", s) else 0) - abs(len(s) - 16) * 0.2)
    best = max(sentences, key=rank)
    return best if len(best) <= max_len else best[:max_len-1] + "…"

def plan_clips(cues, silences=(), target_len=45.0, min_len=12.0, max_len=90.0,
               top_n=10, gap_break=1.2):
    """按字幕间隙/静音点切分：累积到目标时长且遇自然停顿就落刀，
    不在句中切；评分排序取 top_n（时间序输出，带 rank）。"""
    if not cues: raise ShortsError("无字幕 cue：请提供 SRT，或先用静音点/等长切分 plan_by_silence")
    if not (0 < min_len <= target_len <= max_len): raise ShortsError("时长须满足 0<min<=target<=max")
    silence_starts = sorted(s for s, _ in silences)
    clips, cur = [], [cues[0]]
    def flush():
        if cur: clips.append(list(cur))
    for prev, cue in zip(cues, cues[1:]):
        span = cur[-1]["end"] - cur[0]["start"]
        gap = cue["start"] - prev["end"]
        near_silence = any(abs(s - prev["end"]) <= 1.5 for s in silence_starts)
        if span >= max_len or span >= target_len * 1.5 or (span >= target_len and (gap >= gap_break or near_silence)) \
                or (span >= min_len and gap >= gap_break * 2.5):
            flush(); cur = [cue]
        else:
            cur.append(cue)
    flush()
    if len(clips) > 1 and clips[-1][-1]["end"] - clips[-1][0]["start"] < min_len:
        clips[-2].extend(clips.pop())  # 尾巴太短并入上一段，不出碎片
    out = []
    for group in clips:
        start, end = group[0]["start"], group[-1]["end"]
        text = " ".join(c["text"] for c in group)
        score, reasons = score_text(text, end - start)
        out.append({"start": round(start, 2), "end": round(end, 2),
                    "duration": round(end - start, 2), "text": text,
                    "title": make_title(text), "score": score, "reasons": reasons,
                    "cue_count": len(group)})
    ranked = sorted(out, key=lambda c: -c["score"])[:top_n]
    keep = {id(c) for c in ranked}
    result = [c for c in out if id(c) in keep]
    for rank, c in enumerate(sorted(result, key=lambda x: -x["score"]), 1): c["rank"] = rank
    return result

def plan_by_silence(duration, silences=(), target_len=45.0, min_len=10.0):
    """无字幕时：优先在静音点附近落刀，否则等长切。评分中性并明说。"""
    if duration <= 0: raise ShortsError("视频时长须为正")
    cuts, t = [], 0.0
    starts = sorted(s for s, _ in silences)
    while duration - t > target_len * 1.4:
        ideal = t + target_len
        near = [s for s in starts if t + min_len <= s <= ideal + target_len * 0.4]
        cut = min(near, key=lambda s: abs(s - ideal)) if near else ideal
        cuts.append(cut); t = cut
    bounds = [0.0] + cuts + [float(duration)]
    return [{"start": round(a, 2), "end": round(b, 2), "duration": round(b-a, 2),
             "text": "", "title": f"片段 {i+1}（无字幕，未评分）", "score": 50.0,
             "reasons": ["无字幕：按静音点/等长切，分数中性"], "cue_count": 0, "rank": i+1}
            for i, (a, b) in enumerate(zip(bounds, bounds[1:])) if b - a >= 1]

def build_clip_cmd(video, clip, out, ffmpeg="ffmpeg", vertical=False):
    """生成单条切片 ffmpeg 命令（-ss 前置快切+重编码保证帧准）。"""
    cmd = [ffmpeg, "-nostdin", "-y", "-ss", f"{clip['start']:.2f}",
           "-i", str(video), "-t", f"{clip['duration']:.2f}"]
    if vertical:  # 居中裁 9:16（无主体跟踪，诚实标注）
        cmd += ["-vf", "crop='min(iw,ih*9/16)':ih,scale=1080:1920"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac",
            "-movflags", "+faststart", str(out)]
    return cmd

def export_manifest(clips, video, out_json, out_md=None):
    """切片清单导出 JSON（+可选 Markdown），不覆盖已有文件。"""
    data = {"video": str(video), "clip_count": len(clips),
            "note": "评分是字幕规则排序，非播放量预测；标题为规则生成",
            "clips": clips}
    p = no_overwrite(out_json); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path = None
    if out_md:
        rows = ["# 切片清单", "", f"源视频：{video}", "",
                "| 排名 | 标题 | 起止 | 时长 | 评分 | 理由 |", "|---|---|---|---|---|---|"]
        for c in sorted(clips, key=lambda x: x.get("rank", 99)):
            rows.append(f"| {c.get('rank','')} | {c['title']} | {fmt_ts(c['start'])}–{fmt_ts(c['end'])} "
                        f"| {c['duration']}s | {c['score']} | {'；'.join(c['reasons'])} |")
        md_path = no_overwrite(out_md); md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return str(p), (str(md_path) if md_path else None)

def cut_clips(video, clips, outdir, vertical=False, ffmpeg=None, runner=subprocess.run):
    """真切：逐条跑 ffmpeg；任一失败诚实报错并保留已切好的。"""
    exe = ffmpeg or shutil.which("ffmpeg")
    if not exe: raise ShortsError("未找到 ffmpeg，无法真切；可用 build_clip_cmd 导出命令手动跑")
    if not Path(video).is_file(): raise ShortsError(f"视频不存在：{video}")
    outdir = Path(outdir); outdir.mkdir(parents=True, exist_ok=True)
    done = []
    for c in clips:
        safe = re.sub(r"[\\/:*?\"<>|\s]+", "_", c["title"])[:30] or "clip"
        out = no_overwrite(outdir / f"{c.get('rank', len(done)+1):02d}_{safe}.mp4")
        r = runner(build_clip_cmd(video, c, out, exe, vertical),
                   capture_output=True, text=True, timeout=1800)
        if r.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
            raise ShortsError(f"切片失败（{c['title']}，已成功 {len(done)} 条）：{(r.stderr or '')[-800:]}")
        done.append({"title": c["title"], "file": str(out), "size": out.stat().st_size,
                     "start": c["start"], "end": c.get("end", c["start"]+c["duration"]), "score": c["score"]})
    return done

def analyze(video=None, srt_path=None, duration=None, silences=None, **kw):
    """一站式：有 SRT 按字幕切；无 SRT 需 duration（可配静音检测真跑）。"""
    if srt_path:
        cues = parse_srt(Path(srt_path).read_text(encoding="utf-8", errors="ignore"))
        if silences is None and video and shutil.which("ffmpeg"):
            try: silences = detect_silences(video)
            except ShortsError: silences = []
        return plan_clips(cues, silences or (), **{k: v for k, v in kw.items()
                        if k in ("target_len", "min_len", "max_len", "top_n")})
    if duration is None:
        raise ShortsError("无字幕时须提供视频时长 duration（或先 probe）")
    if silences is None and video:
        silences = detect_silences(video)
    return plan_by_silence(duration, silences or (),
                           target_len=kw.get("target_len", 45.0))
