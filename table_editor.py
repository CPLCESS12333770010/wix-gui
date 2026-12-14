# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""表编辑器对话框：像 Orca 那样直接看/改 MSI 的任意表，还能生成 .mst 变换。

只做「打开 → 改 → 另存副本」，绝不动原始文件。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSplitter,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import msi_tables

HERE = Path(__file__).resolve().parent


class TableEditorDialog(QDialog):
    """Orca 式表编辑器。"""

    def __init__(self, msi_path: str | Path | None = None, log=None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("MSI 表编辑器 / 变换生成")
        self.resize(1100, 720)
        self._log = log or (lambda text: None)
        self.msi_path: Path | None = None
        self.table = ""
        self.columns: list[str] = []
        self.snapshot: list[list[str]] = []
        self.keys: list[str] = []
        self._build_ui()
        if msi_path:
            self.open_msi(str(msi_path))

    # ---------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)

        bar = QHBoxLayout()
        btn_open = QPushButton("打开 .msi…")
        btn_open.clicked.connect(lambda: self._pick_msi())
        btn_mst = QPushButton("生成 .mst 变换…")
        btn_mst.clicked.connect(self.on_make_transform)
        self.lbl_file = QLabel("还没有打开文件")
        self.lbl_file.setStyleSheet("color:#666; font-size:11px;")
        bar.addWidget(btn_open)
        bar.addWidget(btn_mst)
        bar.addWidget(self.lbl_file, 1)
        lay.addLayout(bar)

        split = QSplitter(Qt.Horizontal)
        self.lst_tables = QListWidget()
        self.lst_tables.setMinimumWidth(190)
        self.lst_tables.currentTextChanged.connect(self.on_pick_table)
        split.addWidget(self.lst_tables)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.tbl = QTableWidget(0, 0)
        self.tbl.setEditTriggers(QAbstractItemView.DoubleClicked
                                 | QAbstractItemView.EditKeyPressed)
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        rl.addWidget(self.tbl, 1)

        row = QHBoxLayout()
        btn_add = QPushButton("新增行")
        btn_add.clicked.connect(self.on_add_row)
        btn_del = QPushButton("删除选中行")
        btn_del.clicked.connect(self.on_del_row)
        btn_revert = QPushButton("撤销本表修改")
        btn_revert.clicked.connect(lambda: self.on_pick_table(self.table))
        btn_save = QPushButton("保存到副本…")
        btn_save.clicked.connect(self.on_save_copy)
        for btn in (btn_add, btn_del, btn_revert):
            row.addWidget(btn)
        row.addStretch(1)
        row.addWidget(btn_save)
        rl.addLayout(row)

        self.lbl_status = QLabel("双击单元格直接改；主键列也是普通列，改主键等于换一行。")
        self.lbl_status.setStyleSheet("color:#666; font-size:11px;")
        rl.addWidget(self.lbl_status)
        split.addWidget(right)
        split.setSizes([200, 900])
        lay.addWidget(split, 1)

    # ---------------------------------------------------------------- 打开
    def _pick_msi(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "打开安装包", str(HERE),
                                              "Windows 安装包 (*.msi)")
        if path:
            self.open_msi(path)

    def open_msi(self, path: str) -> None:
        try:
            tables = msi_tables.list_tables(path)
        except Exception as exc:                       # noqa: BLE001
            QMessageBox.critical(self, "打开失败", str(exc))
            return
        self.msi_path = Path(path)
        self.lbl_file.setText(f"{self.msi_path.name}（{len(tables)} 张表）")
        self.lst_tables.blockSignals(True)
        self.lst_tables.clear()
        for name in tables:
            self.lst_tables.addItem(QListWidgetItem(name))
        self.lst_tables.blockSignals(False)
        preferred = "Property" if "Property" in tables else tables[0]
        self.lst_tables.setCurrentRow(tables.index(preferred))
        self._log(f"[表编辑器] 打开 {path}，{len(tables)} 张表")

    def on_pick_table(self, name: str) -> None:
        if not name or not self.msi_path:
            return
        try:
            columns, rows = msi_tables.read_table(self.msi_path, name, limit=5000)
            keys = msi_tables.primary_keys(self.msi_path, name)
        except Exception as exc:                       # noqa: BLE001
            QMessageBox.critical(self, "读表失败", str(exc))
            return
        self.table = name
        self.columns = columns
        self.snapshot = [list(r) for r in rows]
        self.keys = keys
        self.tbl.clear()
        self.tbl.setColumnCount(len(columns))
        self.tbl.setHorizontalHeaderLabels(columns)
        self.tbl.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                self.tbl.setItem(r, c, QTableWidgetItem(value))
        self.tbl.resizeColumnsToContents()
        note = "可编辑" if keys else "没有主键，只读更安全"
        self.lbl_status.setText(
            f"{name}：{len(rows)} 行，主键 {keys or '无'}（{note}）。双击单元格改，改完「保存到副本」。")

    # ---------------------------------------------------------------- 编辑
    def _current_rows(self) -> list[list[str]]:
        rows: list[list[str]] = []
        for r in range(self.tbl.rowCount()):
            rows.append([(self.tbl.item(r, c).text() if self.tbl.item(r, c) else "")
                         for c in range(self.tbl.columnCount())])
        return rows

    def on_add_row(self) -> None:
        if not self.columns:
            return
        self.tbl.insertRow(self.tbl.rowCount())
        row = self.tbl.rowCount() - 1
        for c in range(len(self.columns)):
            self.tbl.setItem(row, c, QTableWidgetItem(""))
        self.tbl.scrollToBottom()

    def on_del_row(self) -> None:
        rows = sorted({index.row() for index in self.tbl.selectedIndexes()}, reverse=True)
        if not rows:
            QMessageBox.information(self, "提示", "先选中要删除的行（点左侧行号）。")
            return
        for row in rows:
            self.tbl.removeRow(row)

    def on_save_copy(self) -> None:
        if not self.msi_path or not self.table:
            return
        if not self.keys:
            QMessageBox.warning(self, "不能保存",
                                f"表 {self.table} 没有主键，按行定位不可靠，这里只让你看。")
            return
        index_of = {name: i for i, name in enumerate(self.columns)}
        key_cols = [index_of[k] for k in self.keys]
        current = self._current_rows()

        def key_of(row: list[str]) -> tuple[str, ...]:
            return tuple(row[i] for i in key_cols)

        before = {key_of(row): row for row in self.snapshot}
        after = {key_of(row): row for row in current}

        deletes = [list(key) for key in before if key not in after]
        updates = [(list(key), after[key]) for key, row in before.items()
                   if key in after and after[key] != row]
        inserts = [row for key, row in after.items() if key not in before]

        if not (deletes or updates or inserts):
            QMessageBox.information(self, "没有改动", "这一张表没有变化。")
            return

        default = self.msi_path.with_name(self.msi_path.stem + "-edited.msi")
        out, _ = QFileDialog.getSaveFileName(self, "保存副本到", str(default),
                                             "Windows 安装包 (*.msi)")
        if not out:
            return
        import shutil
        try:
            shutil.copyfile(self.msi_path, out)
            msi_tables.apply_changes(Path(out), self.table, deletes, updates, inserts, self.keys)
        except Exception as exc:                       # noqa: BLE001
            QMessageBox.critical(self, "保存失败", str(exc))
            return
        self._log(f"[表编辑器] {self.table}: 删 {len(deletes)} 改 {len(updates)} "
                  f"增 {len(inserts)} → {out}")
        QMessageBox.information(
            self, "保存成功",
            f"已写入副本：\n{out}\n\n删除 {len(deletes)} 行，修改 {len(updates)} 行，"
            f"新增 {len(inserts)} 行。")

    # ---------------------------------------------------------------- 变换
    def on_make_transform(self) -> None:
        if not self.msi_path:
            QMessageBox.information(self, "提示", "先打开一个 MSI 当「参照包」。")
            return
        data_path, _ = QFileDialog.getOpenFileName(
            self, "选择「改后」的 MSI（参照包 → 这个包 的差量）", str(HERE),
            "Windows 安装包 (*.msi)")
        if not data_path:
            return
        default = self.msi_path.with_name(self.msi_path.stem + "-change.mst")
        out, _ = QFileDialog.getSaveFileName(self, "变换保存到", str(default),
                                             "变换文件 (*.mst)")
        if not out:
            return
        try:
            mst = msi_tables.generate_transform(self.msi_path, data_path, out)
        except Exception as exc:                       # noqa: BLE001
            QMessageBox.critical(self, "生成变换失败", str(exc))
            return
        self._log(f"[变换] {mst}（{mst.stat().st_size:,} 字节）")
        QMessageBox.information(
            self, "完成",
            f"已生成变换：\n{mst}\n\n用法：\n"
            f"msiexec /i 安装包.msi TRANSFORMS={mst.name}\n\n"
            "注意：变换是「安装时套上去」的，只能改表数据；要换文件/加文件请用 .msp 增量补丁。")
