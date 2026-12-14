"""离屏冒烟测试：表编辑器对话框能打开 MSI、切表、改单元格、另存副本。"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QFileDialog  # noqa: E402

import msi_tables  # noqa: E402
from table_editor import TableEditorDialog  # noqa: E402

WORK = ROOT / "output" / "editorui"
SRC = ROOT / "output" / "tablestest" / "v1" / "table-1.0.0.msi"


def main() -> int:
    if not SRC.is_file():
        print("缺样本 MSI，先跑 tools\\tables_test.py")
        return 1
    WORK.mkdir(parents=True, exist_ok=True)
    sample = WORK / "demo.msi"
    shutil.copyfile(SRC, sample)
    out = WORK / "demo-edited.msi"
    if out.exists():
        out.unlink()

    app = QApplication.instance() or QApplication([])
    logs: list[str] = []
    dialog = TableEditorDialog(sample, log=logs.append)
    assert dialog.msi_path is not None, "没打开 MSI"
    print(f"[PASS] 打开 {sample.name}，表数量 {dialog.lst_tables.count()}")
    assert dialog.table == "Property", f"默认选中 {dialog.table}"
    print(f"[PASS] 默认表 {dialog.table}，{dialog.tbl.rowCount()} 行")

    row = next(r for r in range(dialog.tbl.rowCount())
               if dialog.tbl.item(r, 0).text() == "ProductName")
    dialog.tbl.item(row, 1).setText("Edited By Table Editor")
    print("[PASS] 改了一格 ProductName")

    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(out), ""))
    from PySide6.QtWidgets import QMessageBox
    QMessageBox.information = staticmethod(lambda *a, **k: None)
    dialog.on_save_copy()
    assert out.is_file(), "副本没生成"
    _, rows = msi_tables.read_table(out, "Property")
    props = {r[0]: r[1] for r in rows}
    assert props["ProductName"] == "Edited By Table Editor", props.get("ProductName")
    print(f"[PASS] 副本已写入：{out.name}（{out.stat().st_size:,} 字节）")
    print("结果：通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
