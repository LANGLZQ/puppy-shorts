# Changelog

## v1.2.0 (2026-12-23 助手四D组，叠加于 v1.1.0 切片之上)
- MoneyPrinterTurbo式一键流水线（独立模块 shortscore/pipeline.py）：本地素材库扫描（文件名/标签侧车）、文案分镜→素材关键词匹配（优先不复用、无命中明说）、pipeline 一键分镜→匹配→本地TTS配音→字幕烧录合成、批量选题队列 queue-add/list/run（持久化、失败隔离、重试失败项）。
- 只用自己有权本地素材，不抓在线素材、不生成文案；GUI「素材库匹配预览」。测试 31→34 全过（含真合成）。

## v1.1.0 (2026-12-23 D组：长视频自动切片)
- 新增独立模块 shortscore/clipper.py：SRT 字幕解析、ffmpeg silencedetect 静音点真检测、按字幕间隙/静音点切分（不在句中切、尾巴太短并入上一段）、精彩片段规则评分（钩子词/问句/数字/情绪/语速/口头禅扣分，带理由）、高光标题规则生成、切片清单导出 JSON+Markdown（不覆盖）、ffmpeg 切片命令生成与真切（可选居中裁 9:16）。
- CLI：clip-plan（--video/--srt/--duration/--top/--target/--manifest）、clip-cut（--yes 才真切）。测试新增 11 个（含 ffmpeg 真切与静音检测）。
- 诚实标注：评分是字幕规则排序非播放量预测；无转写（需自备 SRT）、无人脸跟踪重构图。
## v1.0.0 (2026-12-22)
- 新建小狗短视频：文案分镜、SRT 生成/烧录、4 模板、竖屏 1080x1920、素材拼接、BGM 混音、本地 TTS 端点对接、无配音静音轨、ffmpeg 真合成 MP4、CLI（plan/srt/render/demo）+ tkinter GUI。
