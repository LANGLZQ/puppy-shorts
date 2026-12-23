# 调研记录（2026-12-22）

只学优点、自写实现，不复制任何一家代码；无广告 / 无 360 式捆绑 / 无会员墙。

## 1. MoneyPrinterTurbo（重点，harry0703/MoneyPrinterTurbo，MIT）
- 搜了谁：GitHub 项目及中文解析文章（CSDN 两篇流水线拆解）。
- 抽什么：主题→文案→逐句分镜→TTS→素材匹配→字幕→BGM→ffmpeg/MoviePy 合成的流水线划分；「文本绑定时间轴生成字幕、与语音天然对齐」；模块可插拔（文案/配音/素材/合成独立）；语速系数、字幕样式参数。
- 落地什么：文案按句分镜+每镜时长估算、SRT 时间轴直接对齐分镜、配音/BGM/字幕/合成模块分离（core 内分段）、模板里带语速与音量参数。
- 没做什么：不接大模型写文案（文案由用户给）、不接 Pexels/Pixabay 在线素材（素材自备）、不内置 Edge/Azure TTS（改对接本地 TTS 端点）、不用 Streamlit/MoviePy（纯标准库+tkinter+ffmpeg 命令行）。

## 2. MoneyPrinterV2（FujiwaraChoki/MoneyPrinterV2，AGPL-3.0）
- 搜了谁：GitHub README、WebNexa/dev.to 解析。
- 抽什么：本地优先（Ollama 本地 LLM、KittenTTS 本地配音、$0 API 成本）；脚本句数控制成片时长（30–60 秒）；9:16 合成管线；模块化。
- 落地什么：本地优先定位——配音对接本机 TTS 端点（如 http://127.0.0.1:端口）、无云依赖、无账号；分镜时长可估总时长。
- 没做什么：不做自动上传 YouTube/Twitter（浏览器自动化有封号风险）、不做 Twitter 机器人/联盟营销/冷邮件模块、不捆绑本地大模型与 TTS 模型权重；AGPL 代码一行未用。

## 3. 剪映 / CapCut（字节跳动，闭源商业）
- 搜了谁：CapCut 深度评测、剪映新手教程、AIGC 工具导航。
- 抽什么：模板先行（选模板→换素材）；9:16/16:9/1:1 画幅预设；自动字幕是核心（静音播放多）；BGM 音量压到人声之下；字幕避开底部/右侧平台按钮区。
- 落地什么：4 个模板预设（知识口播/产品展示/风景混剪/故事叙述）、默认 1080x1920 竖屏可调、BGM/人声音量比例、字幕烧录 MarginV 留安全边。
- 没做什么：无模板商城/特效库/数字人/语音克隆/云同步/会员；不抄其界面与素材。

## 4. ffmpeg 合成类（automated-video-generation 流水线文档、short-form-ffmpeg-cookbook、Wrenbench 单命令合成）
- 搜了谁：GitHub 上 ffmpeg 竖屏流水线文档与 cookbook。
- 抽什么：scale=increase+crop 统一 9:16、concat 拼接、subtitles 滤镜烧录（需 libass）、amix 混音、图片 -loop 1 转片段、无音频轨补 anullsrc 静音、-movflags +faststart、字幕 FontSize 是 libass 虚拟画布单位（取 11–13 而非像素值）、路径冒号需转义。
- 落地什么：以上全部自写进 build_ffmpeg_cmd：图片转片段、视频裁剪缩放、拼接、BGM 混音、字幕烧录、静音轨、faststart、字幕路径转义。
- 没做什么：Ken Burns zoompan 动效、xfade 转场、逐字高亮 ASS、loudnorm 响度归一（列入短板/后续）。

## 5. NarraReel（SanTiwari07/NarraReel，MIT）/ youtube-shorts-pipeline（MIT）/ PurffleShorts（MIT）
- 搜了谁：GitHub 开源短视频生成器三家。
- 抽什么：NarraReel「文案自备、不替你生成内容、无水印无账号、导出 MP4+SRT+配音」；pipeline 的 doctor 环境检查与 CJK 字幕字体意识；PurffleShorts「纯 ffmpeg、每镜先备片段再一次编码、无 MoviePy」。
- 落地什么：文案自备定位、同时导出 MP4+SRT、无 ffmpeg 时诚实报错并给安装命令（doctor 式提示）、纯 ffmpeg 不引 MoviePy。
- 没做什么：逐字动画字幕、声音克隆、自动上传/排期、封面图生成、MCP 接入。

## 6. auto-video-gen（Cuongyd196）/ faceless-ai-video-factory-lite（kokoro-onnx 离线管线）
- 搜了谁：GitHub 模板化新闻短视频与离线 TTS 管线文章。
- 抽什么：多模板（hook/对比/数据/清单/outro）按场景选版式；逐句 TTS 实测时长回填字幕时间轴；离线 CPU 可跑。
- 落地什么：模板按题材分档（语速/镜长/BGM/字幕开关各不同）；分镜时长估算先行、SRT 与分镜同源。
- 没做什么：不内置 kokoro 等 TTS 模型（约 340MB 权重）、无新闻抓取、无 GSAP/HyperFrames 动画层；TTS 实测时长回填需配音服务返回逐句时间，v1 未做（短板）。

## v1.1.0 D组追加调研：长视频切片（2026-12-23）
来源：browser.search 网络+GitHub，只学思路自写，纯标准库+ffmpeg。
| 软件 | 抽什么优点 → 实现了什么 |
|---|---|
| autoclip（zhouxiaoka/autoclip MIT 等） | 长视频→高光片段+标题+字幕、本地优先 → 字幕/静音切分+评分+标题+清单+真切，本地无账号 |
| OpusClip（闭源 SaaS） | Virality Score 排序、静音/填充词清理、标题建议 → 0-100 规则评分带理由（明说非预测）、口头禅扣分、标题生成 |
| auto-editor（Unlicense） | 静音检测切分 → ffmpeg silencedetect 真检测、静音点落刀、无字幕 plan_by_silence |
| OpenShorts 等开源替代 | 转写→排序→重构图流水线划分 → analyze 一站式（字幕优先/静音兜底） |
没做什么为什么：Whisper 转写与大模型选段（需模型权重/API，纯标准库不假装，需自备 SRT）；人脸/说话人跟踪重构图（需 CV 模型，竖屏只做居中裁并明说）；自动发布/排期（平台风控与账号风险）；逐字动画字幕/封面生成（超出本轮）。

## v1.2 轮换调研（2026-12-23 助手四D组，网络+GitHub，只学优点自写）
- MoneyPrinterTurbo（MIT）：选题→LLM文案→素材匹配→TTS→字幕→BGM→合成流水线、批量任务、本地素材可选、字幕样式 → 落地本地素材匹配+一键流水线+批量队列；没做 LLM写稿/在线素材抓取/云TTS/自动发布（版权与定位取舍）。
- PurffleShorts（MIT）：批量/队列、每镜素材不复用、doctor 检查、纯 ffmpeg → 学不复用匹配与队列失败隔离。
- NarraReel（MIT）：文案自备、本地运行、无水印、SRT+MP4 → 保持文案自备定位。
- ffmpeg 流水线类：scale/crop/concat/subtitles/amix → 复用 core 合成。
许可证：只学公开功能概念自写；素材需用户自备有权使用。
