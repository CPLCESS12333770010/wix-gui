# -*- coding: utf-8 -*-
"""验证：feature_tree 向导 = 中文 + 维护界面带「更改/修复/删除」。"""
import sys, os
from pathlib import Path
sys.path.insert(0, r"E:\tc\wix-gui")
import generator, builder, msi_import

out = Path(r"E:\tc\wix-gui\output\maint")
out.mkdir(parents=True, exist_ok=True)
exe = out / "demo.exe"
exe.write_bytes(b"MZ" + b"\0" * 100)
readme = out / "readme.txt"
readme.write_text("hello", encoding="utf-8")

for mode in ("install_dir", "feature_tree"):
    p = generator.Project(
        product_name="维护演示", manufacturer="Cheng Labs", version="1.0.0",
        upgrade_code="{AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE}",
        install_dir_name="MaintDemo", scope="perMachine",
        files=[generator.FileEntry(source=str(exe), relative="demo.exe", shortcut=True),
               generator.FileEntry(source=str(readme), relative="readme.txt")],
        ui_mode=mode, license_rtf="",
    )
    wxs = out / f"{mode}.wxs"
    wxs.write_text(generator.build_wxs_v4(p), encoding="utf-8")
    msi = out / f"{mode}.msi"
    builder.build_msi(wxs, msi, log=lambda s: None, extensions=(builder.UI_EXT,))
    print(f"== {mode}: {msi.name} {msi.stat().st_size:,} 字节")

    props = msi_import.read_properties(msi)
    print("   ARPNOMODIFY =", props.get("ARPNOMODIFY", "（未设置 → 更改可用）"))

    db = msi_import._open_db(msi)
    try:
        dl = [r[0] for r in msi_import._query_optional(db, "SELECT `Dialog` FROM `Dialog`", 1)]
        print("   有维护界面:", "MaintenanceTypeDlg" in dl)
        rows = msi_import._query(db, "SELECT `Control`,`Text` FROM `Control` "
                                     "WHERE `Dialog_`='MaintenanceTypeDlg'", 2)
        for c, t in rows:
            if c in ("ChangeButton", "RepairButton", "RemoveButton", "Title"):
                print(f"   {c:14s} {t}")
    finally:
        msi_import._msi.MsiCloseHandle(db)
