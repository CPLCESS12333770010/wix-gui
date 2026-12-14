"""验证 MSI 解包：编一个带子目录的 MSI，再用管理安装解出文件并核对内容。"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import generator
import msi_import
from builder import build_msi

WORK = ROOT / "output" / "extract"


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK, ignore_errors=True)
    src = WORK / "src"
    (src / "bin").mkdir(parents=True, exist_ok=True)
    (src / "app.txt").write_text("hello from msi\n", encoding="utf-8")
    (src / "bin" / "tool.txt").write_text("nested file\n", encoding="utf-8")
    project = generator.Project(
        product_name="Extract Demo",
        manufacturer="Cheng Labs",
        version="1.0.0",
        install_dir_name="ExtractDemo",
        scope="perMachine",
        files=[
            generator.FileEntry(source=str(src / "app.txt"), relative="app.txt"),
            generator.FileEntry(source=str(src / "bin" / "tool.txt"), relative="bin/tool.txt"),
        ],
        ui_mode="none",
    )
    wxs = WORK / "main.wxs"
    wxs.write_text(generator.build_wxs_v4(project), encoding="utf-8")
    msi = WORK / "extract-demo.msi"
    build_msi(wxs, msi)
    print(f"[OK] 生成 {msi.name} {msi.stat().st_size:,} 字节")

    target = WORK / "unpacked"
    count, total = msi_import.extract_msi(msi, target)
    found = {p.name: p.read_text(encoding="utf-8").strip()
             for p in target.rglob("*.txt")}
    print(f"解出文件：{count} 个 / {total:,} 字节")
    print(f"清单：{sorted(found)}")
    ok = ("app.txt" in found and "tool.txt" in found
          and "hello from msi" in found["app.txt"] and "nested file" in found["tool.txt"])
    print(f"[{'PASS' if ok else 'FAIL'}] 内容与目录结构一致")
    print("结果：" + ("全部通过" if ok else "失败"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
