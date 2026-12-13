# -*- coding: utf-8 -*-
"""打包源码版：只收源码 + 必要资源，排除构建产物与本地缓存。

用法：
    python tools/make_src.py
产物：
    dist\\wix-gui-src.zip
"""
from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist" / "wix-gui-src.zip"

SOURCES = [
    "main.py",
    "generator.py",
    "builder.py",
    "selftest.py",
    "ui_selftest.py",
    "CMakeLists.txt",
    "run.bat",
    "wix-gui.spec",
    "README.md",
    "AI-GENERATED.md",
    "requirements.txt",
    ".gitignore",
    "tools/gen_guid.pl",
    "tools/make_dist.py",
    "tools/make_src.py",
    "assets/wix-gui.ico",
    "assets/icon_1024.png",
    "assets/preview_light.png",
    "assets/preview_dark.png",
    "assets/wix-gui_256.bmp",
    "assets/make_icon.py",
    "assets/verify_icon.py",
    "assets/check_exe_icon.py",
]

SKIP_DIRS = {"build", "dist", "output", "__pycache__", ".git", ".venv", "_internal"}


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    missing: list[str] = []
    count = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel in SOURCES:
            src = ROOT / rel
            if not src.is_file():
                missing.append(rel)
                continue
            zf.write(src, f"wix-gui/{rel}")
            count += 1
    size = OUT.stat().st_size
    print(f"收录 {count} 个文件 -> {OUT}")
    print(f"压缩包大小：{size:,} 字节 ({size / 1024 / 1024:.2f} MB)")
    if missing:
        print("[警告] 缺失：" + ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
