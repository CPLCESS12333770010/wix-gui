# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""端到端自测：不用界面，直接生成 wxs 并调用 WiX 编译出 msi。

用 `python selftest.py` 运行。
"""

from __future__ import annotations

import sys
from pathlib import Path

import builder
import generator
from generator import FileEntry, Project

HERE = Path(__file__).resolve().parent
OUT = HERE / "output"


def main() -> int:
    print("工具链:", builder.detect(refresh=True).detail)
    syntax = builder.wxs_syntax()
    print("语法:", syntax)

    # 造一个假的可执行文件当载荷（MSI 只关心文件存在）
    payload = OUT / "payload" / "hello.exe"
    payload.parent.mkdir(parents=True, exist_ok=True)
    payload.write_bytes(b"MZ" + b"\x00" * 1024)
    readme = OUT / "payload" / "readme.txt"
    readme.write_text("hello wix\n", encoding="utf-8")

    project = Project(
        product_name="Demo 记事本",
        manufacturer="Cheng Labs",
        version="1.0.0",
        scope="perMachine",
        files=[FileEntry(str(payload), shortcut=True), FileEntry(str(readme))],
    )
    errors = project.validate()
    if errors:
        print("校验失败:", errors)
        return 1

    text = generator.build_wxs_v3(project) if syntax == "v3" else generator.build_wxs_v4(project)
    wxs = OUT / "main.wxs"
    wxs.write_text(text, encoding="utf-8")
    print("wxs ->", wxs)

    msi = builder.build_msi(wxs, OUT / "installer.msi", log=lambda line: print("   ", line))
    print("msi ->", msi, f"{msi.stat().st_size:,} 字节")
    return 0


if __name__ == "__main__":
    sys.exit(main())
