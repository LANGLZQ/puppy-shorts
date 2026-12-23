#!/usr/bin/env python3
import subprocess, sys
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
       "--name", "puppy-shorts", "--collect-all", "shortscore", "puppy_shorts.py"]
print("Running:", " ".join(cmd)); raise SystemExit(subprocess.call(cmd))
