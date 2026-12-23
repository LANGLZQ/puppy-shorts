#!/usr/bin/env python3
"""小狗短视频入口：无参数开 GUI，带子命令走 CLI（plan/srt/render/demo）。"""
import sys
from shortscore.cli import main
if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
