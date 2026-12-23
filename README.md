# 小狗短视频 puppy-shorts v1.2.0

文案 → 自动分镜 → 字幕 SRT → ffmpeg 合成竖屏 MP4。纯标准库 + tkinter，ffmpeg 为外部工具。
无广告、无 360 式捆绑弹窗、无会员墙、无水印。

## 功能
- **文案分镜**：按段/句拆分镜（长句按逗号再切），按模板语速估算每镜时长与总时长。
- **字幕 SRT**：时间轴与分镜对齐生成，可单独导出，也可烧录进画面（ffmpeg `subtitles` 滤镜，需 libass）。
- **模板预设（4 个）**：知识口播 / 产品展示 / 风景混剪 / 故事叙述，各带语速、镜长、BGM 音量、字幕开关。
- **竖屏 9:16**：默认 1080x1920，宽高可调（偶数）。
- **素材拼接**：图片转片段、视频裁剪缩放至画幅后拼接；素材不足时循环使用；无素材用模板纯色背景并明说。
- **配音**：① 已有音频文件；② 对接本地 TTS 端点（可配置，如 `http://127.0.0.1:9880/tts`，POST `{"text": ...}` 返回音频字节）；③ 无配音时生成静音轨并明说。TTS 请求失败诚实报错，不生成假配音。
- **背景音乐混音**：BGM 循环铺满、按音量比例与人声 `amix` 混合。
- **真合成**：调用系统 ffmpeg 生成 H.264/AAC MP4（faststart）；无 ffmpeg 诚实报错并给安装命令，不假装成功。
- **安全**：路径防穿越（`safe_join` 拒绝 `..`/绝对路径）；输出不覆盖已有文件，自动改名 `_1`、`_2`…

## 用法
```bash
python puppy_shorts.py                 # 打开 GUI
python puppy_shorts.py plan --text "为什么天空是蓝色的？因为阳光被空气散射。"
python puppy_shorts.py srt  --text "你好。世界。" --out out.srt
python puppy_shorts.py render --text "你好。世界。" --media a.png b.mp4 --bgm music.mp3 --out out.mp4
python puppy_shorts.py render --file script.txt --template product --tts-endpoint http://127.0.0.1:9880/tts --no-burn
python puppy_shorts.py demo            # 生成纯色素材并真合成示例 MP4
```
前置：安装 ffmpeg（Windows `winget install Gyan.FFmpeg`；macOS `brew install ffmpeg`；Linux `apt install ffmpeg`）。
字幕烧录需要带 libass 的 ffmpeg（多数发行版自带）。

## 诚实短板
- **素材需自备**：不接 Pexels 等在线素材库，也没有 AI 生图；没素材只能纯色背景。
- **无内置 TTS 模型**：不捆绑任何语音模型/云 TTS；配音靠本地 TTS 端点或自备音频，否则是静音轨。
- **不写文案**：不接大模型，文案由用户提供；分镜时长是按字数/语速估算，TTS 实际时长不同可能音画略有偏差（v1 未做逐句实测回填）。
- 无转场特效/Ken Burns 动效/逐字高亮字幕/数字人/自动发布；视频素材原声会被丢弃（只用配音+BGM）。
- GUI 未在真机 Windows/macOS 验证（Linux Xvfb 冒烟通过）；打包靠 GitHub Actions 三平台。

## 开发
```bash
python -m unittest discover -s tests -v
python build.py   # PyInstaller 打包（需 pip install pyinstaller）
```
调研与出处见 RESEARCH.md；只学同类优点、自写实现，未复制任何项目代码。

## 长视频自动切片（v1.1）
```bash
python puppy_shorts.py clip-plan --video long.mp4 --srt long.srt --top 10 --target 45 --manifest clips.json
python puppy_shorts.py clip-cut  --video long.mp4 --srt long.srt --outdir clips --vertical --yes
python puppy_shorts.py clip-plan --video long.mp4   # 无字幕：静音点/等长切（未评分，明说）
```
按字幕间隙/静音点落刀、规则评分排序、高光标题、清单 JSON+Markdown、ffmpeg 真切。
诚实标注：评分非播放量预测；不做语音转写（自备 SRT）、不做人脸跟踪（竖屏为居中裁）。

## v1.2 新增（一键流水线+批量队列）
- `python puppy_shorts.py library 素材目录/` 扫描本地素材库；`match --text 文案 --media-dir 素材目录/` 匹配预览。
- `python puppy_shorts.py pipeline --text 文案 --media-dir 素材目录/ --tts-endpoint http://127.0.0.1:9880/tts --out out.mp4` 一键合成。
- 批量选题：`queue-add --topic 选题 --text 文案 --out a.mp4 --media-dir 素材/` → `queue-run`（失败隔离，--retry-failed 重试）。
- 短板：匹配是文件名/标签关键词非视觉理解；不写文案、不抓在线素材。
