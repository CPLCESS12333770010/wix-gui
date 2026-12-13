# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""回归测试：多个快捷方式 + 带子目录的文件夹，端到端编出 msi。

覆盖曾经踩过的坑：
  1. 勾 ≥2 个快捷方式时 RemoveFolder 的 Id 重复（WIX0091）；
  2. 「添加文件夹…」把目录结构拍平（本测试断言 wxs 里出现了嵌套 Directory）；
  3. 快捷方式同名互相覆盖；
  4. perMachine 却把 KeyPath 写进 HKCU。

用 `python test_recursive.py` 运行，非 0 退出码表示失败。
"""

from __future__ import annotations

import sys
from pathlib import Path

import builder
import generator
from generator import FileEntry, Project

HERE = Path(__file__).resolve().parent
OUT = HERE / "output" / "recursive"
FAILS: list[str] = []


def check(ok: bool, label: str, detail: str = "") -> None:
    mark = "PASS" if ok else "FAIL"
    print(f"  [{mark}] {label}" + (f" — {detail}" if detail and not ok else ""))
    if not ok:
        FAILS.append(label)


def make_payload() -> dict[str, Path]:
    """造一个带两层子目录的「游戏目录」。"""
    root = OUT / "payload"
    files = {
        "game.exe": root / "game.exe",
        "editor.exe": root / "editor.exe",
        "readme.txt": root / "readme.txt",
        "data/maps/level1.bin": root / "data" / "maps" / "level1.bin",
        "data/maps/level2.bin": root / "data" / "maps" / "level2.bin",
        "data/config.ini": root / "data" / "config.ini",
    }
    for path in files.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".exe":
            path.write_bytes(b"MZ" + b"\x00" * 512)
        else:
            path.write_text("payload\n", encoding="utf-8")
    return files


def main() -> int:
    print("工具链:", builder.detect(refresh=True).detail)
    syntax = builder.wxs_syntax(refresh=True)
    print("语法:", syntax)

    files = make_payload()
    entries = [
        FileEntry(str(files["game.exe"]), shortcut=True, relative="game.exe"),
        FileEntry(str(files["editor.exe"]), shortcut=True, relative="editor.exe"),
        FileEntry(str(files["readme.txt"]), relative="readme.txt"),
        FileEntry(str(files["data/maps/level1.bin"]), relative="data/maps/level1.bin"),
        FileEntry(str(files["data/maps/level2.bin"]), relative="data/maps/level2.bin"),
        FileEntry(str(files["data/config.ini"]), relative="data/config.ini"),
    ]
    project = Project(
        product_name="Recursive Demo",
        manufacturer="Cheng Labs",
        version="1.0.0",
        scope="perMachine",
        files=entries,
    )
    errors = project.validate()
    if errors:
        print("校验失败:", errors)
        return 1

    text = generator.build_wxs_v3(project) if syntax == "v3" else generator.build_wxs_v4(project)
    wxs = OUT / "main.wxs"
    wxs.parent.mkdir(parents=True, exist_ok=True)
    wxs.write_text(text, encoding="utf-8")

    print("\n[结构断言]")
    check(text.count("rm_start_") == 2, "两个快捷方式各有独立 RemoveFolder Id")
    check('Id="rm_start_folder"' not in text, "不再出现重名的 rm_start_folder")
    check('<Directory Id="DIR_001_data" Name="data">' in text, "data 子目录已生成")
    check('Name="maps"' in text, "maps 二级子目录已生成")
    check('Directory="DIR_001_data"' in text, "data 下的文件挂到 DIR_001_data")
    check('Name="game"' in text and 'Name="editor"' in text, "快捷方式用文件基名，不互相覆盖")
    check('Root="HKLM"' in text and 'Root="HKCU"' not in text, "perMachine 写 HKLM")
    check('WorkingDirectory="INSTALLFOLDER"' in text, "根目录快捷方式的工作目录正确")

    print("\n[编译]")
    msi = builder.build_msi(wxs, OUT / "recursive.msi", log=lambda line: print("   ", line))
    print("msi ->", msi, f"{msi.stat().st_size:,} 字节")

    print("\n[产物断言]")
    check(msi.is_file(), "MSI 已生成")
    head = msi.read_bytes()[:8]
    check(head == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "MSI 文件头是标准复合文档")

    # 用 msiexec 解包验证目录结构真的落到了磁盘（不安装，只 administrative install）
    print("\n[解包验证]")
    import subprocess
    extract = OUT / "extracted"
    if extract.exists():
        import shutil
        shutil.rmtree(extract)
    extract.mkdir(parents=True)
    proc = subprocess.run(["msiexec", "/a", str(msi), "/qn", f"TARGETDIR={extract}"],
                          capture_output=True, text=True, timeout=180)
    extracted_root = None
    for candidate in extract.rglob("game.exe"):
        extracted_root = candidate.parent
        break
    check(extracted_root is not None, "解包后能找到 game.exe")
    if extracted_root:
        check((extracted_root / "data" / "maps" / "level1.bin").is_file(),
              "解包后保留 data\\maps 层级")
        check((extracted_root / "data" / "config.ini").is_file(),
              "解包后保留 data 层级")
        print(f"   解包目录：{extracted_root}")
    else:
        print("   msiexec 输出：", proc.stdout[-400:], proc.stderr[-400:])

    print()
    if FAILS:
        print(f"结果: 失败（{len(FAILS)} 项）：" + "; ".join(FAILS))
        return 1
    print("结果: 全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
