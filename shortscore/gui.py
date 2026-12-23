"""tkinter GUI：分组清楚，深/浅一致。"""
import threading
import tkinter as tk
from tkinter import filedialog, ttk
from .core import TEMPLATES, ShortsError, __version__, make_srt, plan, render, write_text_no_overwrite

THEMES = {"light": {"bg": "#f4f6f8", "fg": "#1c2430", "card": "#ffffff"},
          "dark": {"bg": "#161c24", "fg": "#e8edf3", "card": "#1f2833"}}

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"小狗短视频 v{__version__}"); self.geometry("860x680"); self.theme = "light"
        self.media = []
        self._build(); self._apply()

    def _build(self):
        top = ttk.Frame(self, padding=8); top.pack(fill="x")
        ttk.Label(top, text="小狗短视频 — 文案分镜 · 字幕 · 竖屏合成").pack(side="left")
        ttk.Button(top, text="深/浅切换", command=self._toggle).pack(side="right")

        g1 = ttk.LabelFrame(self, text="① 文案（按句自动分镜）", padding=8); g1.pack(fill="x", padx=10, pady=4)
        self.text = tk.Text(g1, height=5, wrap="word"); self.text.pack(fill="x")
        self.text.insert("1.0", "为什么天空是蓝色的？因为阳光被空气散射。蓝光散射最强，所以我们看到蓝色天空。")

        g2 = ttk.LabelFrame(self, text="② 模板与画幅", padding=8); g2.pack(fill="x", padx=10, pady=4)
        self.tpl = tk.StringVar(value="knowledge")
        for k, v in TEMPLATES.items():
            ttk.Radiobutton(g2, text=v["name"], value=k, variable=self.tpl).pack(side="left", padx=4)
        ttk.Label(g2, text="宽").pack(side="left"); self.w = tk.StringVar(value="1080")
        ttk.Entry(g2, textvariable=self.w, width=6).pack(side="left")
        ttk.Label(g2, text="高").pack(side="left"); self.h = tk.StringVar(value="1920")
        ttk.Entry(g2, textvariable=self.h, width=6).pack(side="left")
        self.burn = tk.BooleanVar(value=True)
        ttk.Checkbutton(g2, text="烧录字幕", variable=self.burn).pack(side="left", padx=8)

        g3 = ttk.LabelFrame(self, text="③ 素材与音频（素材需自备；无配音则静音轨）", padding=8)
        g3.pack(fill="x", padx=10, pady=4)
        ttk.Button(g3, text="添加图片/视频素材…", command=self._add_media).pack(side="left")
        ttk.Button(g3, text="素材库匹配预览…", command=self._match_library).pack(side="left", padx=4)
        self.media_label = ttk.Label(g3, text="未选素材（将用纯色背景）"); self.media_label.pack(side="left", padx=6)
        row = ttk.Frame(g3); row.pack(fill="x", pady=4)
        ttk.Label(row, text="本地 TTS 端点（可空）").pack(side="left")
        self.tts = tk.StringVar(); ttk.Entry(row, textvariable=self.tts, width=34).pack(side="left", padx=4)
        ttk.Label(row, text="BGM 文件（可空）").pack(side="left")
        self.bgm = tk.StringVar(); ttk.Entry(row, textvariable=self.bgm, width=24).pack(side="left", padx=4)
        ttk.Button(row, text="选…", command=lambda: self.bgm.set(filedialog.askopenfilename() or self.bgm.get())).pack(side="left")
        ttk.Label(row, text="BGM 音量").pack(side="left"); self.bgm_vol = tk.StringVar(value="0.15")
        ttk.Entry(row, textvariable=self.bgm_vol, width=5).pack(side="left")

        g4 = ttk.LabelFrame(self, text="④ 输出（不覆盖已有文件，自动改名）", padding=8)
        g4.pack(fill="x", padx=10, pady=4)
        ttk.Button(g4, text="查看分镜", command=self._plan).pack(side="left", padx=2)
        ttk.Button(g4, text="导出 SRT…", command=self._srt).pack(side="left", padx=2)
        ttk.Button(g4, text="合成 MP4…", command=self._render).pack(side="left", padx=2)
        self.log = tk.Text(self, height=12, wrap="word"); self.log.pack(fill="both", expand=True, padx=10, pady=6)

    def _apply(self):
        t = THEMES[self.theme]; self.configure(bg=t["bg"])
        for w in (self.text, self.log):
            w.configure(bg=t["card"], fg=t["fg"], insertbackground=t["fg"])

    def _toggle(self):
        self.theme = "dark" if self.theme == "light" else "light"; self._apply()

    def _say(self, msg):
        self.log.insert("end", str(msg) + "\n"); self.log.see("end")

    def _add_media(self):
        files = filedialog.askopenfilenames(filetypes=[("图片/视频", "*.png *.jpg *.jpeg *.webp *.mp4 *.mov *.mkv *.webm")])
        self.media = list(files); self.media_label.configure(text=f"已选 {len(files)} 个素材")

    def _match_library(self):
        directory = filedialog.askdirectory(title="选择本地素材库（只用自己有权素材）")
        if not directory:
            return
        try:
            from . import pipeline as _pl
            from .core import split_scenes
            scenes = split_scenes(self.text.get("1.0", "end").strip(), self.tpl.get())
            lib = _pl.scan_library(directory)
            self._say(f"素材库 {len(lib)} 个素材，匹配预览：")
            for m in _pl.match_scenes(scenes, lib):
                self._say(f"镜{m['scene_index']} [{m['score']}] {m['media'] or '纯色背景'} — {m['reason']}")
            self.media = [m["media"] for m in _pl.match_scenes(scenes, lib) if m["media"]]
            self.media_label.configure(text=f"素材库匹配 {len(self.media)} 个")
        except Exception as e:
            self._say(f"匹配失败：{e}")

    def _plan(self):
        try:
            p = plan(self.text.get("1.0", "end"), self.tpl.get())
            self._say(f"模板 {p['template_name']}，{p['scene_count']} 镜，总时长 {p['total_duration']}s")
            for s in p["scenes"]:
                self._say(f"  镜{s['index']} [{s['start']}–{s['end']}s] {s['text']}")
        except ShortsError as e:
            self._say(f"错误：{e}")

    def _srt(self):
        path = filedialog.asksaveasfilename(defaultextension=".srt", filetypes=[("SRT 字幕", "*.srt")])
        if not path: return
        try:
            from .core import split_scenes
            out = write_text_no_overwrite(path, make_srt(split_scenes(self.text.get("1.0", "end"), self.tpl.get())))
            self._say(f"SRT 已生成：{out}")
        except ShortsError as e:
            self._say(f"错误：{e}")

    def _render(self):
        path = filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=[("MP4 视频", "*.mp4")])
        if not path: return
        text, tpl, media = self.text.get("1.0", "end"), self.tpl.get(), list(self.media)
        kw = dict(template=tpl, media=media, burn=self.burn.get(),
                  width=int(self.w.get() or 1080), height=int(self.h.get() or 1920),
                  tts_endpoint=self.tts.get().strip() or None,
                  bgm=self.bgm.get().strip() or None,
                  bgm_volume=float(self.bgm_vol.get() or 0.15))
        self._say("合成中…（ffmpeg 真合成，无 ffmpeg 会诚实报错）")
        def work():
            try:
                r = render(text, path, **kw)
                msg = "\n".join([f"提示：{n}" for n in r["notes"]] +
                                [f"MP4 已生成：{r['output']}（{r['size']} 字节）", f"SRT：{r['srt']}"])
            except Exception as e:
                msg = f"错误：{e}"
            self.after(0, self._say, msg)
        threading.Thread(target=work, daemon=True).start()

def run_gui():
    App().mainloop(); return 0
