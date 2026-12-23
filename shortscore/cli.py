import argparse, json, sys
from pathlib import Path
from .core import (TEMPLATES, ShortsError, __version__, make_srt, no_overwrite, plan,
                   probe, render, split_scenes, write_solid_png, write_text_no_overwrite)

def _text(args):
    if getattr(args, "file", None):
        return Path(args.file).read_text(encoding="utf-8")
    if getattr(args, "text", None):
        return args.text
    raise ShortsError("请用 --text 或 --file 提供文案")

def main(argv=None):
    ap = argparse.ArgumentParser(prog="puppy-shorts", description="小狗短视频：文案分镜→字幕→ffmpeg 合成竖屏 MP4")
    ap.add_argument("--version", action="version", version=f"puppy-shorts {__version__}")
    sub = ap.add_subparsers(dest="cmd")
    for name in ("plan", "srt", "render"):
        p = sub.add_parser(name)
        p.add_argument("--text"); p.add_argument("--file")
        p.add_argument("--template", default="knowledge", choices=list(TEMPLATES))
        if name == "srt":
            p.add_argument("--out", default="output.srt")
        if name == "render":
            p.add_argument("--out", default="output.mp4")
            p.add_argument("--media", nargs="*", default=[], help="图片/视频素材（不足时循环使用）")
            p.add_argument("--voice", help="已有配音音频文件")
            p.add_argument("--tts-endpoint", help="本地 TTS 端点，如 http://127.0.0.1:9880/tts")
            p.add_argument("--bgm", help="背景音乐文件")
            p.add_argument("--bgm-volume", type=float); p.add_argument("--voice-volume", type=float)
            p.add_argument("--width", type=int); p.add_argument("--height", type=int)
            p.add_argument("--fps", type=int)
            g = p.add_mutually_exclusive_group()
            g.add_argument("--burn", action="store_true", default=None, help="烧录字幕")
            g.add_argument("--no-burn", dest="burn", action="store_false", help="不烧录字幕")
    d = sub.add_parser("demo", help="生成纯色素材并真合成一条示例 MP4")
    d.add_argument("--outdir", default="demo-output"); d.add_argument("--template", default="knowledge", choices=list(TEMPLATES))
    d.add_argument("--width", type=int, default=540); d.add_argument("--height", type=int, default=960)
    for _n in ("clip-plan", "clip-cut"):
        p = sub.add_parser(_n, help="长视频切片：字幕/静音分析评分（v1.1）" if _n=="clip-plan" else "按计划真切（需 --yes）")
        p.add_argument("--video"); p.add_argument("--srt"); p.add_argument("--duration", type=float)
        p.add_argument("--top", type=int, default=10); p.add_argument("--target", type=float, default=45)
        p.add_argument("--manifest", help="导出切片清单 JSON 路径")
        if _n == "clip-cut":
            p.add_argument("--outdir", default="clips"); p.add_argument("--vertical", action="store_true")
            p.add_argument("--yes", action="store_true")
    p = sub.add_parser("library", help="扫描本地素材库（文件名/标签）")
    p.add_argument("dir")
    p = sub.add_parser("match", help="文案分镜与本地素材库匹配预览")
    p.add_argument("--text"); p.add_argument("--file"); p.add_argument("--media-dir", required=True)
    p.add_argument("--template", default="knowledge", choices=list(TEMPLATES))
    p = sub.add_parser("pipeline", help="一键流水线：分镜→素材匹配→配音→字幕合成")
    p.add_argument("--text"); p.add_argument("--file"); p.add_argument("--out", default="output.mp4")
    p.add_argument("--media-dir", default=""); p.add_argument("--template", default="knowledge", choices=list(TEMPLATES))
    p.add_argument("--tts-endpoint"); p.add_argument("--bgm")
    p.add_argument("--width", type=int); p.add_argument("--height", type=int)
    q = sub.add_parser("queue-add", help="批量选题队列：入队（需自备文案）")
    q.add_argument("--queue", default="shorts-queue.json"); q.add_argument("--topic", default="")
    q.add_argument("--text"); q.add_argument("--file"); q.add_argument("--out", required=True)
    q.add_argument("--media-dir", default=""); q.add_argument("--template", default="knowledge", choices=list(TEMPLATES))
    q.add_argument("--tts-endpoint"); q.add_argument("--bgm")
    q = sub.add_parser("queue-list", help="批量队列列表")
    q.add_argument("--queue", default="shorts-queue.json"); q.add_argument("--status", default="")
    q = sub.add_parser("queue-run", help="顺序跑批量队列（失败隔离）")
    q.add_argument("--queue", default="shorts-queue.json"); q.add_argument("--limit", type=int, default=0)
    q.add_argument("--retry-failed", action="store_true"); q.add_argument("--width", type=int); q.add_argument("--height", type=int)
    sub.add_parser("gui", help="打开图形界面")
    args = ap.parse_args(argv)
    try:
        if args.cmd in (None, "gui"):
            from .gui import run_gui; return run_gui()
        if args.cmd == "plan":
            print(json.dumps(plan(_text(args), args.template), ensure_ascii=False, indent=2)); return 0
        if args.cmd == "srt":
            scenes = split_scenes(_text(args), args.template)
            out = write_text_no_overwrite(args.out, make_srt(scenes))
            print(f"SRT 已生成：{out}（{len(scenes)} 镜，总时长 {scenes[-1]['end']}s）"); return 0
        if args.cmd == "render":
            r = render(_text(args), args.out, template=args.template, media=args.media,
                       voice=args.voice, bgm=args.bgm, tts_endpoint=args.tts_endpoint,
                       burn=args.burn, width=args.width, height=args.height, fps=args.fps,
                       bgm_volume=args.bgm_volume, voice_volume=args.voice_volume)
            for n in r["notes"]: print("提示：", n)
            print(f"MP4 已生成：{r['output']}（{r['size']} 字节，{r['width']}x{r['height']}，"
                  f"{r['total_duration']}s，字幕{'已烧录' if r['burn_subtitles'] else '未烧录'}）")
            print(f"SRT：{r['srt']}"); return 0
        if args.cmd == "demo":
            outdir = Path(args.outdir); outdir.mkdir(parents=True, exist_ok=True)
            colors = [(26, 35, 50), (20, 70, 60), (90, 45, 30)]
            media = [write_solid_png(outdir / f"scene{i+1}.png", rgb=c) for i, c in enumerate(colors)]
            text = "为什么天空是蓝色的？因为阳光被空气散射。蓝光散射最强，所以我们看到蓝色天空。"
            r = render(text, outdir / "demo.mp4", template=args.template, media=media,
                       width=args.width, height=args.height)
            for n in r["notes"]: print("提示：", n)
            print(f"示例 MP4：{r['output']}（{r['size']} 字节，{r['total_duration']}s）")
            print("ffprobe：", json.dumps(probe(r["output"]), ensure_ascii=False)); return 0
        if args.cmd in ("clip-plan", "clip-cut"):
            from .clipper import analyze, cut_clips, export_manifest, fmt_ts
            if not args.srt and not args.video and not args.duration:
                raise ShortsError("请给 --srt 字幕，或 --video/--duration")
            duration = args.duration
            if duration is None and args.video and not args.srt:
                info = probe(args.video)
                duration = float(info["format"]["duration"]) if info else None
            clips = analyze(video=args.video, srt_path=args.srt, duration=duration,
                            top_n=args.top, target_len=args.target, min_len=min(12.0, args.target))
            for c in sorted(clips, key=lambda x: x.get("rank", 99)):
                print(f"#{c.get('rank')} [{c['score']}] {fmt_ts(c['start'])}-{fmt_ts(c['end'])} "
                      f"{c['duration']}s 《{c['title']}》 {'；'.join(c['reasons'])}")
            if args.manifest:
                j, m = export_manifest(clips, args.video or args.srt, args.manifest,
                                       str(args.manifest) + ".md")
                print("清单：", j, m)
            if args.cmd == "clip-cut":
                if not args.video: raise ShortsError("真切须给 --video")
                if not args.yes:
                    print("未加 --yes，未真切（先看上面计划，确认后加 --yes）"); return 0
                for d in cut_clips(args.video, clips, args.outdir, vertical=args.vertical):
                    print(f"✅ {d['file']}（{d['size']} 字节）")
            return 0
        if args.cmd in ("library", "match", "pipeline", "queue-add", "queue-list", "queue-run"):
            from . import pipeline as _pl
            if args.cmd == "library":
                lib = _pl.scan_library(args.dir)
                for m in lib: print(f"[{m['kind']}] {m['name']} 标签:{','.join(m['tags'])}")
                print(f"共 {len(lib)} 个素材（只读扫描）"); return 0
            if args.cmd == "match":
                scenes = split_scenes(_text(args), args.template)
                for m in _pl.match_scenes(scenes, _pl.scan_library(args.media_dir)):
                    print(f"镜{m['scene_index']} [{m['score']}] {m['media'] or '纯色背景'} — {m['reason']} | {m['text']}")
                return 0
            if args.cmd == "pipeline":
                r = _pl.pipeline_one(_text(args), args.out, template=args.template,
                                     media_dir=args.media_dir, tts_endpoint=args.tts_endpoint,
                                     bgm=args.bgm, width=args.width, height=args.height)
                for m in r["matches"]: print(f"镜{m['scene_index']} 素材 {m['media'] or '纯色'}（{m['reason']}）")
                for n in r["notes"]: print("提示：", n)
                print(f"MP4 已生成：{r['render']['output']}（{r['render']['size']} 字节）SRT：{r['render']['srt']}")
                return 0
            queue = _pl.BatchQueue(args.queue)
            if args.cmd == "queue-add":
                item = queue.add(args.topic, _text(args), args.out, template=args.template,
                                 media_dir=args.media_dir, tts_endpoint=args.tts_endpoint, bgm=args.bgm)
                print(f"已入队 {item['id']} 《{item['topic']}》→ {item['out']}"); return 0
            if args.cmd == "queue-list":
                for i in queue.list(args.status):
                    print(f"{i['id']} [{i['status']}] 《{i['topic']}》→ {i['out']}" + (f" 错误:{i['error']}" if i["error"] else ""))
                return 0
            if args.retry_failed: print(f"重置失败项 {queue.retry_failed()} 个")
            kw = {k: v for k, v in (("width", args.width), ("height", args.height)) if v}
            for i in queue.run(limit=args.limit, **kw):
                print(f"{i['id']} [{i['status']}] 《{i['topic']}》" + (f" {i['result']}" if i["result"] else f" 错误:{i['error']}"))
            return 0
    except ShortsError as e:
        print(f"错误：{e}", file=sys.stderr); return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
