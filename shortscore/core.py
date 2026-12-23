"""小狗短视频核心：分镜 / SRT / 模板 / 本地 TTS 对接 / ffmpeg 合成。纯标准库。"""
from __future__ import annotations
import json, math, os, re, shutil, struct, subprocess, urllib.request, urllib.error, wave, zlib
from pathlib import Path

__version__ = "1.2.0"
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}

class ShortsError(Exception):
    pass

TEMPLATES = {
    "knowledge": {"name": "知识口播", "width": 1080, "height": 1920, "fps": 30,
                  "chars_per_sec": 4.5, "min_scene": 1.8, "max_scene": 8.0,
                  "bgm_volume": 0.12, "voice_volume": 1.0, "subtitle_size": 12,
                  "burn_subtitles": True, "bg_color": "0x1a2332",
                  "desc": "一句一镜、字幕烧录、BGM 压低，适合口播讲解。"},
    "product": {"name": "产品展示", "width": 1080, "height": 1920, "fps": 30,
                "chars_per_sec": 5.0, "min_scene": 1.5, "max_scene": 6.0,
                "bgm_volume": 0.25, "voice_volume": 1.0, "subtitle_size": 13,
                "burn_subtitles": True, "bg_color": "0xf5f0e8",
                "desc": "节奏更快、BGM 更明显，适合商品卖点展示。"},
    "scenery": {"name": "风景混剪", "width": 1080, "height": 1920, "fps": 30,
                "chars_per_sec": 3.5, "min_scene": 2.5, "max_scene": 10.0,
                "bgm_volume": 0.6, "voice_volume": 0.9, "subtitle_size": 11,
                "burn_subtitles": False, "bg_color": "0x0e2a1f",
                "desc": "每镜更长、BGM 为主、默认不烧字幕，适合风景/氛围混剪。"},
    "story": {"name": "故事叙述", "width": 1080, "height": 1920, "fps": 24,
              "chars_per_sec": 4.0, "min_scene": 2.0, "max_scene": 9.0,
              "bgm_volume": 0.18, "voice_volume": 1.0, "subtitle_size": 12,
              "burn_subtitles": True, "bg_color": "0x241a2e",
              "desc": "24fps、停顿感更强，适合故事/情感叙述。"},
}

def get_template(name):
    if name not in TEMPLATES:
        raise ShortsError(f"未知模板 {name!r}，可选：{', '.join(TEMPLATES)}")
    return dict(TEMPLATES[name])

def split_scenes(text, template="knowledge", chars_per_sec=None, min_scene=None, max_scene=None):
    tpl = get_template(template)
    cps = float(chars_per_sec or tpl["chars_per_sec"])
    mn = float(min_scene if min_scene is not None else tpl["min_scene"])
    mx = float(max_scene if max_scene is not None else tpl["max_scene"])
    if cps <= 0 or mn <= 0 or mx < mn:
        raise ShortsError("语速/时长参数不合法")
    if not text or not text.strip():
        raise ShortsError("文案为空")
    pieces = []
    for para in re.split(r"\n+", text.strip()):
        para = para.strip()
        if not para:
            continue
        for sent in re.findall(r"[^。！？!?；;]+[。！？!?；;]?", para):
            sent = sent.strip()
            if not sent:
                continue
            # 过长句按逗号再切，避免一镜字幕太长
            while len(sent) > 42:
                cut = max(sent.rfind("，", 0, 42), sent.rfind(",", 0, 42), sent.rfind("、", 0, 42))
                if cut < 10:
                    break
                pieces.append(sent[:cut + 1].strip()); sent = sent[cut + 1:].strip()
            if sent:
                pieces.append(sent)
    if not pieces:
        raise ShortsError("文案拆不出分镜")
    scenes, t = [], 0.0
    for i, p in enumerate(pieces, 1):
        dur = round(min(mx, max(mn, len(p) / cps + 0.3)), 3)
        scenes.append({"index": i, "text": p, "start": round(t, 3),
                       "end": round(t + dur, 3), "duration": dur})
        t += dur
    return scenes

def _ts(sec):
    ms = int(round(sec * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def make_srt(scenes):
    if not scenes:
        raise ShortsError("无分镜，无法生成 SRT")
    return "\n".join(f"{s['index']}\n{_ts(s['start'])} --> {_ts(s['end'])}\n{s['text']}\n" for s in scenes)

def plan(text, template="knowledge", **kw):
    scenes = split_scenes(text, template, **kw)
    return {"template": template, "template_name": get_template(template)["name"],
            "scene_count": len(scenes), "total_duration": scenes[-1]["end"], "scenes": scenes}

# ---------- 路径安全 ----------
def safe_join(base, name):
    """把 name 拼到 base 下，拒绝绝对路径与 .. 穿越。"""
    if not name or Path(name).is_absolute():
        raise ShortsError(f"不安全的路径：{name!r}")
    base_r = Path(base).expanduser().resolve()
    target = (base_r / name).resolve()
    if target != base_r and base_r not in target.parents:
        raise ShortsError(f"路径穿越被拒绝：{name!r}")
    return target

def no_overwrite(path):
    """已存在则自动改名 _1、_2…，绝不覆盖。"""
    p = Path(path).expanduser()
    if not p.exists():
        return p
    for i in range(1, 10000):
        cand = p.with_name(f"{p.stem}_{i}{p.suffix}")
        if not cand.exists():
            return cand
    raise ShortsError("同名文件太多，无法自动改名")

def check_media(path, kinds=("image", "video")):
    p = Path(path).expanduser()
    if not p.is_file():
        raise ShortsError(f"素材不存在：{p}")
    ext = p.suffix.lower()
    ok = (("image" in kinds and ext in IMAGE_EXTS) or ("video" in kinds and ext in VIDEO_EXTS)
          or ("audio" in kinds and ext in AUDIO_EXTS))
    if not ok:
        raise ShortsError(f"不支持的素材类型：{p.name}")
    return p.resolve()

def write_text_no_overwrite(path, content):
    out = no_overwrite(path); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8"); return out

# ---------- 静音轨 / 纯色图（标准库生成） ----------
def write_silence_wav(path, duration, rate=48000):
    out = no_overwrite(path); out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes(b"\x00\x00\x00\x00" * int(rate * duration))
    return out

def write_solid_png(path, width=540, height=960, rgb=(26, 35, 50)):
    out = no_overwrite(path); out.parent.mkdir(parents=True, exist_ok=True)
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    raw = b"".join(b"\x00" + bytes(rgb) * width for _ in range(height))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    out.write_bytes(png); return out

# ---------- 本地 TTS 端点 ----------
def fetch_tts(text, endpoint, out_path, timeout=60):
    """POST {"text": ...} 到可配置端点（如 http://127.0.0.1:9880/tts），
    期望直接返回音频字节。失败诚实报错，绝不生成假配音。"""
    if not endpoint or not re.match(r"^https?://", endpoint):
        raise ShortsError("TTS 端点须为 http(s):// 地址，如 http://127.0.0.1:9880/tts")
    if not text.strip():
        raise ShortsError("TTS 文案为空")
    req = urllib.request.Request(endpoint, data=json.dumps({"text": text}).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
    except (urllib.error.URLError, OSError) as e:
        raise ShortsError(f"TTS 端点请求失败（{endpoint}）：{e}。请确认本地 TTS 服务已启动，或改用无配音（静音轨）。") from e
    if len(data) < 100:
        raise ShortsError(f"TTS 端点返回内容过小（{len(data)} 字节），疑似不是音频，未保存。")
    out = no_overwrite(out_path); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data); return out

# ---------- ffmpeg 合成 ----------
def find_ffmpeg():
    return shutil.which("ffmpeg")

def _escape_sub(path):
    return str(path).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")

def build_ffmpeg_cmd(scenes, media, output, tpl, width, height, fps,
                     voice=None, bgm=None, burn=False, srt_path=None, ffmpeg="ffmpeg"):
    cmd = [ffmpeg, "-nostdin", "-y"]
    for i, sc in enumerate(scenes):
        if media:
            m = media[i % len(media)]
            if m.suffix.lower() in IMAGE_EXTS:
                cmd += ["-loop", "1", "-t", str(sc["duration"]), "-i", str(m)]
            else:
                cmd += ["-t", str(sc["duration"]), "-i", str(m)]
        else:
            cmd += ["-f", "lavfi", "-t", str(sc["duration"]),
                    "-i", f"color=c={tpl['bg_color']}:s={width}x{height}:r={fps}"]
    n = len(scenes); total = scenes[-1]["end"]
    voice_idx = bgm_idx = None
    if voice:
        cmd += ["-i", str(voice)]; voice_idx = n
    if bgm:
        cmd += ["-stream_loop", "-1", "-i", str(bgm)]; bgm_idx = n + (1 if voice else 0)
    if not voice and not bgm:
        cmd += ["-f", "lavfi", "-t", str(total), "-i", "anullsrc=r=48000:cl=stereo"]; voice_idx = n
    fc = []
    for i in range(n):
        fc.append(f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
                  f"crop={width}:{height},setsar=1,fps={fps},format=yuv420p[v{i}]")
    fc.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vcat]")
    vlabel = "[vcat]"
    if burn and srt_path:
        style = (f"FontSize={tpl['subtitle_size']},Bold=1,PrimaryColour=&H00FFFFFF,"
                 f"OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=40")
        fc.append(f"[vcat]subtitles='{_escape_sub(srt_path)}':force_style='{style}'[vout]")
        vlabel = "[vout]"
    if voice_idx is not None and bgm_idx is not None:
        fc.append(f"[{voice_idx}:a]aresample=48000,volume={tpl['voice_volume']},apad,atrim=0:{total}[va]")
        fc.append(f"[{bgm_idx}:a]aresample=48000,volume={tpl['bgm_volume']},atrim=0:{total}[ba]")
        fc.append("[va][ba]amix=inputs=2:duration=first:dropout_transition=0[aout]")
    elif bgm_idx is not None:
        fc.append(f"[{bgm_idx}:a]aresample=48000,volume={tpl['bgm_volume']},atrim=0:{total}[aout]")
    else:
        fc.append(f"[{voice_idx}:a]aresample=48000,volume={tpl['voice_volume']},apad,atrim=0:{total}[aout]")
    cmd += ["-filter_complex", ";".join(fc), "-map", vlabel, "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-t", str(total),
            "-movflags", "+faststart", str(output)]
    return cmd

def render(text, output, template="knowledge", media=(), voice=None, bgm=None,
           tts_endpoint=None, burn=None, width=None, height=None, fps=None,
           bgm_volume=None, voice_volume=None, workdir=None):
    tpl = get_template(template)
    if bgm_volume is not None: tpl["bgm_volume"] = float(bgm_volume)
    if voice_volume is not None: tpl["voice_volume"] = float(voice_volume)
    width = int(width or tpl["width"]); height = int(height or tpl["height"]); fps = int(fps or tpl["fps"])
    if width % 2 or height % 2 or width < 144 or height < 144:
        raise ShortsError("宽高须为不小于 144 的偶数（H.264 要求）")
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise ShortsError("未找到 ffmpeg：请先安装（Windows: winget install Gyan.FFmpeg；"
                          "macOS: brew install ffmpeg；Linux: apt install ffmpeg）后重试。未生成任何视频。")
    scenes = split_scenes(text, template)
    media_paths = [check_media(m) for m in media]
    notes = []
    if not media_paths:
        notes.append("未提供素材：使用模板纯色背景（素材需自备，见 README）。")
    out = no_overwrite(output)
    if out.suffix.lower() != ".mp4":
        raise ShortsError("输出须为 .mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(workdir) if workdir else out.parent
    work.mkdir(parents=True, exist_ok=True)
    srt_path = write_text_no_overwrite(work / (out.stem + ".srt"), make_srt(scenes))
    voice_path = None
    if voice:
        voice_path = check_media(voice, kinds=("audio",))
    elif tts_endpoint:
        voice_path = fetch_tts(text, tts_endpoint, work / (out.stem + "_voice.wav"))
        notes.append(f"配音来自本地 TTS 端点 {tts_endpoint}。")
    else:
        notes.append("无配音：已生成静音轨（不是真人/合成语音）。")
    bgm_path = check_media(bgm, kinds=("audio",)) if bgm else None
    do_burn = tpl["burn_subtitles"] if burn is None else bool(burn)
    cmd = build_ffmpeg_cmd(scenes, media_paths, out, tpl, width, height, fps,
                           voice=voice_path, bgm=bgm_path, burn=do_burn,
                           srt_path=srt_path, ffmpeg=ffmpeg)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        tail = (proc.stderr or "")[-1500:]
        if do_burn and "subtitles" in tail:
            tail += "\n提示：当前 ffmpeg 可能未编译 libass（subtitles 滤镜），可关掉字幕烧录重试。"
        raise ShortsError(f"ffmpeg 合成失败（退出码 {proc.returncode}）：\n{tail}")
    return {"output": str(out), "srt": str(srt_path), "size": out.stat().st_size,
            "scenes": scenes, "total_duration": scenes[-1]["end"],
            "width": width, "height": height, "burn_subtitles": do_burn, "notes": notes}

def probe(path):
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    p = subprocess.run([ffprobe, "-v", "error", "-show_entries",
                        "stream=codec_type,codec_name,width,height", "-show_entries",
                        "format=duration,size", "-of", "json", str(path)],
                       capture_output=True, text=True)
    return json.loads(p.stdout) if p.returncode == 0 and p.stdout else None
