"""验证 patch.build_patch_for_project：旧 MSI 当基线，当前工程当新版本，产出 .msp。"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import generator
import patch
from builder import build_msi

WORK = ROOT / "output" / "patchmod"
UPGRADE = "{9F3C0B4E-1D2A-4E5B-8C7D-6A5B4C3D2E1F}"


def project(version: str, text: str, extra: bool, folder: Path) -> generator.Project:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "app.txt").write_text(text, encoding="utf-8")
    files = [generator.FileEntry(source=str(folder / "app.txt"), relative="app.txt")]
    if extra:
        (folder / "new.txt").write_text("new file\n", encoding="utf-8")
        files.append(generator.FileEntry(source=str(folder / "new.txt"), relative="new.txt"))
    return generator.Project(
        product_name="Patch Mod Demo",
        manufacturer="Cheng Labs",
        version=version,
        upgrade_code=UPGRADE,
        install_dir_name="PatchModDemo",
        scope="perMachine",
        files=files,
        ui_mode="none",
    )


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK, ignore_errors=True)
    old = project("1.0.0", "version one\n", False, WORK / "old")
    wxs = WORK / "old.wxs"
    wxs.write_text(generator.build_wxs_v4(old), encoding="utf-8")
    old_msi = WORK / "old.msi"
    build_msi(wxs, old_msi)
    print(f"[OK] 旧包 {old_msi.name} {old_msi.stat().st_size:,} 字节")

    new = project("1.2.0", "version two patched\n", True, WORK / "new")
    msp = WORK / "patch-1.2.0.msp"
    lines: list[str] = []
    try:
        patch.build_patch_for_project(new, old_msi, msp, out_dir=WORK / "new",
                                      log=lines.append)
    except Exception as exc:              # noqa: BLE001
        print("\n".join(lines[-6:]))
        print(f"[FAIL] {exc}")
        return 1
    print("\n".join(lines))
    ok = msp.is_file() and msp.stat().st_size > 0
    print(f"[{'PASS' if ok else 'FAIL'}] 补丁 {msp.name} {msp.stat().st_size:,} 字节")
    print("结果：" + ("通过" if ok else "失败"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
