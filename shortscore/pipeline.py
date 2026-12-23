"""一键短视频流水线增强（v1.2 新增，独立模块，对标 MoneyPrinterTurbo）。

学 MoneyPrinterTurbo 的选题→文案分镜→素材匹配→配音→字幕→合成
流水线与批量任务、PurffleShorts 的批量/队列、NarraReel 的文案自备
定位等公开功能概念，全部自写。诚实边界：
- 只用用户自己有权使用的本地素材库，不抓在线素材、不生成文案
  （无大模型写稿，选题队列需自备文案）；
- 素材匹配是文件名/标签关键词打分，不是视觉理解；
- 配音接本地 TTS 端点（core.fetch_tts），失败诚实报错不假配音；
  无配音静音轨明说。字幕烧录走 core.render 的 ffmpeg subtitles。
"""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path

from .core import (AUDIO_EXTS, IMAGE_EXTS, VIDEO_EXTS, ShortsError, plan,
                   render, split_scenes)

_STOP = set("的了是在和与或及把被让给对从到为以之其这那有无不也都就而但"
            "什么怎么如何为什么请问一下看看这个那个我们你们他们自己可以"
            "the a an and or of to in for on with is are".split())


def _tokens(text):
    toks = []
    for tok in re.findall(r"[a-z0-9]+|[一-鿿]+", str(text).lower()):
        if tok in _STOP:
            continue
        if re.fullmatch(r"[一-鿿]+", tok) and len(tok) > 2:
            toks += [tok[i:i + 2] for i in range(len(tok) - 1)]
        elif len(tok) >= 2:
            toks.append(tok)
    return [t for t in toks if t not in _STOP]


def scan_library(directory, recursive=True):
    """扫描本地素材库：图片/视频/音频 + 同名 .txt/.tags 标签侧车文件。

    返回 [{path,name,kind,tags,size}]。只读扫描，不改素材。
    """
    root = Path(directory).expanduser()
    if not root.is_dir():
        raise ShortsError(f"素材库目录不存在：{root}")
    files = root.rglob("*") if recursive else root.glob("*")
    out = []
    for p in sorted(files):
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        kind = ("image" if ext in IMAGE_EXTS else
                "video" if ext in VIDEO_EXTS else
                "audio" if ext in AUDIO_EXTS else None)
        if not kind:
            continue
        tags = _tokens(p.stem.replace("_", " ").replace("-", " "))
        for sidecar in (p.with_suffix(".txt"), p.with_suffix(".tags")):
            if sidecar.is_file():
                try:
                    tags += _tokens(sidecar.read_text(encoding="utf-8",
                                                       errors="replace"))
                except OSError:
                    pass
        out.append({"path": str(p), "name": p.name, "kind": kind,
                    "tags": sorted(set(tags)), "size": p.stat().st_size})
    return out


def match_scenes(scenes, library, allow_reuse=False):
    """每镜匹配本地素材：场景关键词 ∩ 素材标签打分，优先不复用。

    返回 [{scene_index,text,media,score,matched_terms,reason}]；
    无素材/无命中时 media=None 并明说（合成时纯色背景）。
    """
    visual = [m for m in library if m["kind"] in ("image", "video")]
    used, out = set(), []
    for sc in scenes:
        terms = set(_tokens(sc["text"]))
        best, best_score, best_hits = None, 0, []
        for m in visual:
            if not allow_reuse and m["path"] in used:
                continue
            hits = sorted(terms & set(m["tags"]))
            score = len(hits)
            if score > best_score:
                best, best_score, best_hits = m, score, hits
        if best is None and visual and not allow_reuse and len(used) >= len(visual):
            # 素材用完：允许循环复用并明说
            best = visual[len(out) % len(visual)]
            out.append({"scene_index": sc["index"], "text": sc["text"],
                        "media": best["path"], "score": 0, "matched_terms": [],
                        "reason": "素材不足，循环复用"})
            continue
        if best is None or best_score == 0:
            fallback = None
            if visual:
                pool = [m for m in visual if m["path"] not in used] or visual
                fallback = pool[0]
            if fallback:
                used.add(fallback["path"])
                out.append({"scene_index": sc["index"], "text": sc["text"],
                            "media": fallback["path"], "score": 0,
                            "matched_terms": [],
                            "reason": "无关键词命中，按顺序取未用素材（非视觉理解）"})
            else:
                out.append({"scene_index": sc["index"], "text": sc["text"],
                            "media": None, "score": 0, "matched_terms": [],
                            "reason": "素材库为空，合成时用纯色背景"})
            continue
        used.add(best["path"])
        out.append({"scene_index": sc["index"], "text": sc["text"],
                    "media": best["path"], "score": best_score,
                    "matched_terms": best_hits,
                    "reason": f"关键词命中 {'/'.join(best_hits)}"})
    return out


def pipeline_one(text, output, template="knowledge", media_dir="",
                 media=(), voice=None, bgm=None, tts_endpoint=None,
                 burn=None, width=None, height=None, fps=None):
    """一键流水线：分镜→素材匹配→(TTS)→字幕烧录合成。返回全过程报告。"""
    planned = plan(text, template)
    library = scan_library(media_dir) if media_dir else []
    matches = match_scenes(planned["scenes"], library) if media_dir else []
    chosen = [m["media"] for m in matches if m["media"]] or list(media)
    # 匹配数==镜数时 render 的循环正好逐镜对齐；不足则按序循环（报告明说）
    result = render(text, output, template=template, media=chosen,
                    voice=voice, bgm=bgm, tts_endpoint=tts_endpoint,
                    burn=burn, width=width, height=height, fps=fps)
    return {"plan": planned, "library_size": len(library),
            "matches": matches, "render": result,
            "notes": result.get("notes", []) +
                     (["素材只用本地素材库（请确认自己有权使用）。"]
                      if media_dir else [])}


class BatchQueue:
    """批量选题队列（持久化 JSON）：入队/列表/顺序跑/失败隔离/重试。

    每项：topic 选题名 + text 自备文案（不替你写文案）+ template/
    media_dir/out/tts_endpoint。run 的 renderer 可注入便于测试，
    默认 pipeline_one 真合成。
    """

    def __init__(self, path):
        self.path = Path(path).expanduser()
        self.items = []
        if self.path.exists():
            try:
                self.items = json.loads(self.path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                self.items = []

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.items, ensure_ascii=False, indent=2),
                             encoding="utf-8")

    def add(self, topic, text, out, template="knowledge", media_dir="",
            tts_endpoint=None, bgm=None):
        if not str(text).strip():
            raise ShortsError("队列项需要自备文案 text（不替你生成文案）")
        if any(i["out"] == str(out) and i["status"] in ("pending", "running")
               for i in self.items):
            raise ShortsError(f"输出已在队列中，避免重复：{out}")
        item = {"id": uuid.uuid4().hex[:8], "topic": topic or "未命名选题",
                "text": text, "out": str(out), "template": template,
                "media_dir": media_dir, "tts_endpoint": tts_endpoint,
                "bgm": bgm, "status": "pending", "error": "", "result": None}
        self.items.append(item)
        self._save()
        return item

    def list(self, status=""):
        return [i for i in self.items if not status or i["status"] == status]

    def remove(self, item_id):
        before = len(self.items)
        self.items = [i for i in self.items if i["id"] != item_id]
        self._save()
        return len(self.items) < before

    def retry_failed(self):
        n = 0
        for i in self.items:
            if i["status"] == "failed":
                i["status"] = "pending"; i["error"] = ""; n += 1
        self._save()
        return n

    def run(self, renderer=None, limit=0, **render_kw):
        renderer = renderer or (lambda item: pipeline_one(
            item["text"], item["out"], template=item["template"],
            media_dir=item["media_dir"], tts_endpoint=item["tts_endpoint"],
            bgm=item["bgm"], **render_kw))
        done = []
        for item in self.items:
            if item["status"] != "pending":
                continue
            if limit and len(done) >= limit:
                break
            item["status"] = "running"; self._save()
            try:
                result = renderer(item)
                item["status"] = "done"; item["error"] = ""
                item["result"] = {"output": result["render"]["output"],
                                  "size": result["render"]["size"],
                                  "scenes": result["plan"]["scene_count"]}
            except Exception as exc:  # 失败隔离：记错继续下一条
                item["status"] = "failed"; item["error"] = str(exc)
            self._save()
            done.append(item)
        return done
