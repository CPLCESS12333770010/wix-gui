"""验证：任意表读取/改写、.mst 生成与应用、补丁序号。"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import generator
import msi_tables
import patch
from builder import build_msi

WORK = ROOT / "output" / "tablestest"
UPGRADE = "{5C1D2E3F-4A5B-4C6D-8E9F-0A1B2C3D4E5F}"
ok_count = 0
fail_count = 0


def check(cond: bool, label: str, detail: str = "") -> None:
    global ok_count, fail_count
    if cond:
        ok_count += 1
        print(f"  [PASS] {label}" + (f" —— {detail}" if detail else ""))
    else:
        fail_count += 1
        print(f"  [FAIL] {label}" + (f" —— {detail}" if detail else ""))


def make(version: str, text: str, extra: bool, folder: Path,
         product_code: str = "") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "app.txt").write_text(text, encoding="utf-8")
    files = [generator.FileEntry(source=str(folder / "app.txt"), relative="app.txt")]
    if extra:
        (folder / "extra.txt").write_text("extra\n", encoding="utf-8")
        files.append(generator.FileEntry(source=str(folder / "extra.txt"), relative="extra.txt"))
    project = generator.Project(
        product_name="Table Demo",
        manufacturer="Cheng Labs",
        version=version,
        upgrade_code=UPGRADE,
        product_code=product_code,
        install_dir_name="TableDemo",
        scope="perMachine",
        files=files,
        ui_mode="none",
    )
    wxs = folder / "main.wxs"
    wxs.write_text(generator.build_wxs_v4(project), encoding="utf-8")
    msi = folder / f"table-{version}.msi"
    build_msi(wxs, msi)
    return msi


def main() -> int:
    if WORK.exists():
        shutil.rmtree(WORK, ignore_errors=True)
    old_msi = make("1.0.0", "v1\n", False, WORK / "v1")
    print(f"旧包 {old_msi.name} {old_msi.stat().st_size:,} 字节")

    print("== 任意表读取 ==")
    tables = msi_tables.list_tables(old_msi)
    check("Property" in tables, "能列出表", f"{len(tables)} 张")
    columns, rows = msi_tables.read_table(old_msi, "Property")
    check(columns == ["Property", "Value"], "列名正确", str(columns))
    props = {r[0]: r[1] for r in rows}
    check(props.get("ProductName") == "Table Demo", "读到 ProductName", props.get("ProductName", ""))
    keys = msi_tables.primary_keys(old_msi, "Property")
    check(keys == ["Property"], "主键识别", str(keys))

    print("== 自由改表（Orca 式） ==")
    edited = WORK / "edited.msi"
    shutil.copyfile(old_msi, edited)
    target_row = next(r for r in rows if r[0] == "ProductName")
    new_row = ["ProductName", "Table Demo EDITED"]
    msi_tables.apply_changes(edited, "Property", [], [(target_row, new_row)], [], keys)
    _, rows2 = msi_tables.read_table(edited, "Property")
    props2 = {r[0]: r[1] for r in rows2}
    check(props2.get("ProductName") == "Table Demo EDITED", "UPDATE 生效", props2.get("ProductName", ""))

    msi_tables.apply_changes(edited, "Property", [], [],
                             [["MyCustomProp", "hello"]], keys)
    _, rows3 = msi_tables.read_table(edited, "Property")
    check(any(r[0] == "MyCustomProp" for r in rows3), "INSERT 生效")
    msi_tables.apply_changes(edited, "Property", [["MyCustomProp"]], [], [], keys)
    _, rows4 = msi_tables.read_table(edited, "Property")
    check(not any(r[0] == "MyCustomProp" for r in rows4), "DELETE 生效")

    print("== .mst 变换 ==")
    # 变换用于「同一安装包 + 不同设置」：这里造一份加了自定义属性的副本当目标。
    # 改版本号/增删文件这类活儿 Windows Installer 不允许用 MST 提交，得用 .msp。
    target_msi = WORK / "target.msi"
    shutil.copyfile(old_msi, target_msi)
    msi_tables.apply_changes(target_msi, "Property", [], [],
                             [["BuildStamp", "2026-12-14"]], keys)
    mst = WORK / "settings.mst"
    msi_tables.generate_transform(old_msi, target_msi, mst)
    head = mst.read_bytes()[:8]
    check(mst.is_file() and mst.stat().st_size > 0, "生成 .mst", f"{mst.stat().st_size:,} 字节")
    check(head == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",
          "是合法的复合文档（Windows Installer 认的类型）", head.hex())
    print("  说明：变换在“安装时”生效（msiexec /i app.msi TRANSFORMS=settings.mst），")
    print("        本会话不是管理员，装不了包，落盘验证没法做——这条如实保留。")

    print("== 补丁序号（多补丁排序） ==")
    project = generator.Project(
        product_name="Table Demo", manufacturer="Cheng Labs", version="1.2.0",
        upgrade_code=UPGRADE, install_dir_name="TableDemo", scope="perMachine",
        files=[generator.FileEntry(source=str(WORK / "v1" / "app.txt"), relative="app.txt")],
        ui_mode="none",
    )
    lines: list[str] = []
    msp = WORK / "p2.msp"
    patch.build_patch_for_project(project, old_msi, msp, sequence=2,
                                  out_dir=WORK / "p2work", log=lines.append)
    check(msp.is_file() and msp.stat().st_size > 0, "生成第二号补丁", f"{msp.stat().st_size:,} 字节")
    wxs_text = (WORK / "p2work" / "patch.wxs").read_text(encoding="utf-8")
    check('Supersede="yes"' in wxs_text and 'Version="1.2.0.2"' in wxs_text,
          "PatchFamily 带序号（第 4 段）与取代标记")

    print(f"\n结果：{ok_count} 项通过，{fail_count} 项失败")
    return 0 if fail_count == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
