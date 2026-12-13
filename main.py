# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。
# 声明见项目根目录 AI-GENERATED.md。
"""WiX GUI —— 用 Qt6(PySide6) 给 WiX Toolset 包一层可视化工装。

运行：python main.py
自检：python main.py --selftest   （窗口起来一秒后自动退出）
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QComboBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton,
    QPlainTextEdit, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import builder
import generator
from generator import FileEntry, Project

APP_TITLE = "WiX GUI —— Qt6 安装包工装"
def _base_dir() -> Path:
    """打包后是 exe 所在目录（不是 _internal），源码运行时是脚本目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


HERE = _base_dir()
DEFAULT_OUT = HERE / "output"


def icon_path() -> Path | None:
    """找图标：打包后挨着 exe，源码运行时在 assets\\ 下。"""
    for base in (_base_dir(), Path(__file__).resolve().parent):
        for rel in ("wix-gui.ico", "assets/wix-gui.ico"):
            candidate = base / rel
            if candidate.is_file():
                return candidate
    return None


# ------------------------------------------------------------------ 后台编译
class BuildWorker(QThread):
    log_line = Signal(str)
    done = Signal(bool, str)

    def __init__(self, wxs: Path, msi: Path) -> None:
        super().__init__()
        self.wxs = wxs
        self.msi = msi

    def run(self) -> None:  # noqa: D102
        try:
            out = builder.build_msi(self.wxs, self.msi, log=self.log_line.emit)
            self.done.emit(True, str(out))
        except Exception as exc:                      # noqa: BLE001
            self.log_line.emit(f"[错误] {exc}")
            self.done.emit(False, str(exc))


# ------------------------------------------------------------------ 主窗口
class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1080, 760)
        self.entries: list[FileEntry] = []
        self.worker: BuildWorker | None = None

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self._build_product_panel())
        splitter.addWidget(self._build_files_panel())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([420, 640])
        root.addWidget(splitter, 3)

        root.addWidget(self._build_action_bar())

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(5000)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)
        mono.setPointSize(9)
        self.log.setFont(mono)
        log_box = QGroupBox("构建日志")
        log_lay = QVBoxLayout(log_box)
        log_lay.setContentsMargins(6, 6, 6, 6)
        log_lay.addWidget(self.log)
        root.addWidget(log_box, 2)

        self.statusBar().showMessage(builder.detect().detail)
        self.write("已启动。工具链：" + builder.detect().detail)
        self.write(f"工作目录：{HERE}")
        self.refresh_tool_state()

    # ---------- 界面搭建 ----------
    def _build_product_panel(self) -> QWidget:
        box = QGroupBox("产品信息")
        form = QFormLayout(box)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self.edt_name = QLineEdit("MyApp")
        self.edt_vendor = QLineEdit("MyCompany")
        self.edt_version = QLineEdit("1.0.0")
        self.edt_upgrade = QLineEdit(generator.Project().upgrade_code)
        self.edt_upgrade.setFont(QFont("Consolas", 9))
        btn_new_guid = QPushButton("重新生成")
        btn_new_guid.setFixedWidth(88)
        btn_new_guid.clicked.connect(self.on_new_guid)

        guid_row = QHBoxLayout()
        guid_row.setContentsMargins(0, 0, 0, 0)
        guid_row.addWidget(self.edt_upgrade, 1)
        guid_row.addWidget(btn_new_guid)

        self.edt_dirname = QLineEdit()
        self.edt_dirname.setPlaceholderText("留空则与产品名相同")
        self.cmb_scope = QComboBox()
        self.cmb_scope.addItem("perMachine（装到 Program Files，需管理员）", "perMachine")
        self.cmb_scope.addItem("perUser（装到用户目录，免管理员）", "perUser")
        self.edt_msiname = QLineEdit("installer")

        form.addRow("产品名称", self.edt_name)
        form.addRow("厂商 / 作者", self.edt_vendor)
        form.addRow("版本号", self.edt_version)
        form.addRow("UpgradeCode", guid_row)
        form.addRow("安装目录名", self.edt_dirname)
        form.addRow("安装范围", self.cmb_scope)
        form.addRow("输出 MSI 名", self.edt_msiname)

        hint = QLabel("UpgradeCode 是升级识别码，发布后要一直保持不变；\n"
                      "产品名 / 版本可以随时改。")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#666; font-size:11px;")
        form.addRow("", hint)
        return box

    def _build_files_panel(self) -> QWidget:
        box = QGroupBox("安装文件")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(6, 6, 6, 6)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["文件", "安装相对路径", "创建快捷方式"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        lay.addWidget(self.table, 1)

        bar = QHBoxLayout()
        for text, slot in (
            ("添加文件…", self.on_add_files),
            ("添加文件夹…", self.on_add_dir),
            ("移除", self.on_remove),
            ("上移", lambda: self.on_move(-1)),
            ("下移", lambda: self.on_move(1)),
        ):
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            bar.addWidget(btn)
        bar.addStretch(1)
        lay.addLayout(bar)

        tip = QLabel("提示：把 .exe 勾选上\"创建快捷方式\"，会在开始菜单和桌面各放一个入口。")
        tip.setStyleSheet("color:#666; font-size:11px;")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        return box

    def _build_action_bar(self) -> QWidget:
        bar = QWidget()
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(0, 0, 0, 0)

        self.btn_wxs = QPushButton("① 生成 .wxs 源码")
        self.btn_wxs.clicked.connect(self.on_generate_wxs)
        self.btn_msi = QPushButton("② 构建 .msi 安装包")
        self.btn_msi.setDefault(True)
        self.btn_msi.clicked.connect(self.on_build)
        btn_open = QPushButton("打开输出目录")
        btn_open.clicked.connect(self.on_open_output)
        btn_save = QPushButton("保存工程…")
        btn_save.clicked.connect(self.on_save_project)
        btn_load = QPushButton("载入工程…")
        btn_load.clicked.connect(self.on_load_project)
        btn_clear = QPushButton("清空日志")
        btn_clear.clicked.connect(lambda: self.log.clear())

        for btn in (self.btn_wxs, self.btn_msi, btn_open, btn_save, btn_load):
            btn.setMinimumHeight(34)
            lay.addWidget(btn)
        lay.addStretch(1)
        lay.addWidget(btn_clear)
        return bar

    # ---------- 工具 ----------
    def write(self, text: str) -> None:
        """写日志；WiX 的 error / 失败行标红，便于一眼定位。"""
        lower = text.lower()
        if "error wix" in lower or text.startswith("[失败]") or " 错误" in text:
            cursor = self.log.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            fmt = QTextCharFormat()
            fmt.setForeground(QColor("#c62828"))
            cursor.setCharFormat(fmt)
            cursor.insertText(text + "\n")
            self.log.setTextCursor(cursor)
            return
        self.log.appendPlainText(text)

    def refresh_tool_state(self, refresh: bool = False) -> None:
        tool = builder.detect(refresh=refresh)
        self.btn_msi.setEnabled(tool.ok and self.worker is None)
        self.btn_msi.setToolTip(tool.detail)

    def collect_project(self) -> Project | None:
        project = Project(
            product_name=self.edt_name.text().strip(),
            manufacturer=self.edt_vendor.text().strip(),
            version=self.edt_version.text().strip(),
            upgrade_code=self.edt_upgrade.text().strip(),
            install_dir_name=self.edt_dirname.text().strip(),
            scope=self.cmb_scope.currentData(),
            files=list(self.entries),
        )
        errors = project.validate()
        if errors:
            QMessageBox.warning(self, "请先修正这些问题", "\n".join("· " + e for e in errors))
            return None
        return project

    # ---------- 文件表 ----------
    def sync_table(self) -> None:
        self.table.setRowCount(len(self.entries))
        for row, entry in enumerate(self.entries):
            item_name = QTableWidgetItem(entry.name)
            item_path = QTableWidgetItem(entry.relative or entry.name)
            item_path.setToolTip(entry.source)
            item_short = QTableWidgetItem()
            item_short.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            item_short.setCheckState(Qt.Checked if entry.shortcut else Qt.Unchecked)
            if not entry.is_exe:
                item_short.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(row, 0, item_name)
            self.table.setItem(row, 1, item_path)
            self.table.setItem(row, 2, item_short)
        self.table.resizeColumnToContents(2)

    def read_shortcut_flags(self) -> None:
        for row, entry in enumerate(self.entries):
            item = self.table.item(row, 2)
            if item is not None and item.flags() & Qt.ItemIsUserCheckable:
                entry.shortcut = item.checkState() == Qt.Checked

    # ---------- 事件：文件 ----------
    def on_add_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "选择要安装的文件")
        added = 0
        for path in paths:
            if any(e.source == path for e in self.entries):
                continue
            entry = FileEntry(path, shortcut=path.lower().endswith(".exe"))
            self.entries.append(entry)
            added += 1
        if added:
            self.sync_table()
            self.write(f"已添加 {added} 个文件。")

    def on_add_dir(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择要整个打包的文件夹")
        if not folder:
            return
        base = Path(folder)
        added = 0
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            if any(e.source == str(path) for e in self.entries):
                continue
            rel = path.relative_to(base).as_posix()
            self.entries.append(FileEntry(str(path), relative=rel))
            added += 1
        self.sync_table()
        self.write(f"已从 {folder} 添加 {added} 个文件（保留子目录结构）。")

    def on_remove(self) -> None:
        self.read_shortcut_flags()
        rows = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        for row in rows:
            del self.entries[row]
        if rows:
            self.sync_table()

    def on_move(self, delta: int) -> None:
        self.read_shortcut_flags()
        rows = sorted({index.row() for index in self.table.selectedIndexes()})
        if not rows:
            return
        target = rows[0] + delta
        if not 0 <= target < len(self.entries):
            return
        entry = self.entries.pop(rows[0])
        self.entries.insert(target, entry)
        self.sync_table()
        self.table.selectRow(target)

    def on_new_guid(self) -> None:
        self.edt_upgrade.setText(generator.Project().upgrade_code)

    # ---------- 事件：生成 / 构建 ----------
    def on_generate_wxs(self) -> None:
        self.read_shortcut_flags()
        project = self.collect_project()
        if project is None:
            return
        syntax = builder.wxs_syntax(refresh=True)
        text = generator.build_wxs_v3(project) if syntax == "v3" else generator.build_wxs_v4(project)
        out_dir = DEFAULT_OUT
        out_dir.mkdir(parents=True, exist_ok=True)
        wxs_path = out_dir / "main.wxs"
        wxs_path.write_text(text, encoding="utf-8")
        self.write(f"[OK] 已生成 {wxs_path}（{syntax} 语法，{len(project.files)} 个文件）")
        self.statusBar().showMessage(f"已生成 {wxs_path}")

    def on_build(self) -> None:
        if self.worker is not None:
            return
        self.read_shortcut_flags()
        project = self.collect_project()
        if project is None:
            return
        tool = builder.detect(refresh=True)
        if not tool.ok:
            self.refresh_tool_state()
            QMessageBox.critical(self, "缺少 WiX", tool.detail)
            return

        out_dir = DEFAULT_OUT
        out_dir.mkdir(parents=True, exist_ok=True)
        wxs_path = out_dir / "main.wxs"
        syntax = builder.wxs_syntax(refresh=True)
        text = generator.build_wxs_v3(project) if syntax == "v3" else generator.build_wxs_v4(project)
        wxs_path.write_text(text, encoding="utf-8")
        self.write(f"[OK] 已生成 {wxs_path}（{syntax} 语法）")

        msi_name = (self.edt_msiname.text().strip() or "installer") + ".msi"
        msi_path = out_dir / msi_name

        self.write("=" * 60)
        self.worker = BuildWorker(wxs_path, msi_path)
        self.worker.log_line.connect(self.write)
        self.worker.done.connect(self.on_build_done)
        self.btn_msi.setEnabled(False)
        self.btn_wxs.setEnabled(False)
        self.write(f"开始构建 → {msi_path}")
        self.worker.start()

    def on_build_done(self, ok: bool, payload: str) -> None:
        self.worker = None
        self.btn_wxs.setEnabled(True)
        self.refresh_tool_state()
        if ok:
            size = os.path.getsize(payload) / 1024 if os.path.isfile(payload) else 0
            self.write("=" * 60)
            self.write(f"[成功] {payload}（{size:,.0f} KB）")
            self.statusBar().showMessage(f"构建成功：{payload}")
            QMessageBox.information(self, "构建成功",
                                    f"已生成安装包：\n{payload}\n\n大小 {size:,.0f} KB")
        else:
            self.write("=" * 60)
            self.write("[失败] " + payload)
            self.statusBar().showMessage("构建失败，见日志")
            QMessageBox.critical(self, "构建失败", payload)

    # ---------- 事件：杂项 ----------
    def on_open_output(self) -> None:
        DEFAULT_OUT.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(["explorer", str(DEFAULT_OUT)])

    def on_save_project(self) -> None:
        self.read_shortcut_flags()
        path, _ = QFileDialog.getSaveFileName(
            self, "保存工程", str(HERE / "project.wixgui.json"), "WiX GUI 工程 (*.json)")
        if not path:
            return
        data = {
            "product_name": self.edt_name.text(),
            "manufacturer": self.edt_vendor.text(),
            "version": self.edt_version.text(),
            "upgrade_code": self.edt_upgrade.text(),
            "install_dir_name": self.edt_dirname.text(),
            "scope": self.cmb_scope.currentData(),
            "msi_name": self.edt_msiname.text(),
            "files": [{"source": e.source, "shortcut": e.shortcut,
                       "relative": e.relative} for e in self.entries],
        }
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.write(f"[OK] 工程已保存：{path}")

    def on_load_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "载入工程", str(HERE), "WiX GUI 工程 (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception as exc:                      # noqa: BLE001
            QMessageBox.critical(self, "读取失败", str(exc))
            return
        if not isinstance(data, dict):
            QMessageBox.critical(self, "工程格式不对", "工程文件的根节点应该是一个 JSON 对象。")
            return
        files_raw = data.get("files", [])
        if not isinstance(files_raw, list):
            QMessageBox.critical(self, "工程格式不对", "files 字段应该是数组。")
            return
        entries: list[FileEntry] = []
        bad: list[str] = []
        for item in files_raw:
            if not isinstance(item, dict) or not item.get("source"):
                bad.append(str(item)[:80])
                continue
            entries.append(FileEntry(str(item["source"]),
                                     bool(item.get("shortcut")),
                                     str(item.get("relative") or "")))
        if bad:
            self.write(f"[警告] 跳过 {len(bad)} 条无 source 字段的文件记录。")
        self.edt_name.setText(str(data.get("product_name", "")))
        self.edt_vendor.setText(data.get("manufacturer", ""))
        self.edt_version.setText(data.get("version", ""))
        self.edt_upgrade.setText(data.get("upgrade_code", ""))
        self.edt_dirname.setText(data.get("install_dir_name", ""))
        index = self.cmb_scope.findData(data.get("scope", "perMachine"))
        if index >= 0:
            self.cmb_scope.setCurrentIndex(index)
        self.edt_msiname.setText(str(data.get("msi_name", "installer")))
        self.entries = entries
        self.sync_table()
        self.write(f"[OK] 已载入工程：{path}（{len(self.entries)} 个文件）")


def selfcheck() -> int:
    """无界面自检：生成 wxs 并编出 msi，结果写进 output\\selfcheck.log。

    打包成 windowed exe 后没有控制台，所以结果落文件；
    退出码 0 = 通过。
    """
    out_dir = DEFAULT_OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "selfcheck.log"
    lines: list[str] = []

    def log(text: str = "") -> None:
        lines.append(text)

    try:
        payload = out_dir / "payload" / "hello.exe"
        payload.parent.mkdir(parents=True, exist_ok=True)
        if not payload.is_file():
            payload.write_bytes(b"MZ" + b"\x00" * 512)

        tool = builder.detect(refresh=True)
        log(f"工具链: {tool.detail}")
        log(f"语法: {builder.wxs_syntax()}")

        project = Project(
            product_name="Packaged Demo",
            manufacturer="Cheng Labs",
            version="1.0.0",
            scope="perMachine",
            files=[generator.FileEntry(str(payload), shortcut=True)],
        )
        errors = project.validate()
        if errors:
            log("校验失败: " + "; ".join(errors))
            log_path.write_text("\n".join(lines), encoding="utf-8")
            return 1

        syntax = builder.wxs_syntax()
        text = (generator.build_wxs_v3(project) if syntax == "v3"
                else generator.build_wxs_v4(project))
        wxs = out_dir / "selfcheck.wxs"
        wxs.write_text(text, encoding="utf-8")
        log(f"wxs -> {wxs}")

        msi = builder.build_msi(wxs, out_dir / "selfcheck.msi", log=log)
        log(f"msi -> {msi} ({msi.stat().st_size:,} 字节)")
        log("结果: 通过")
        log_path.write_text("\n".join(lines), encoding="utf-8")
        return 0
    except Exception as exc:                          # noqa: BLE001
        log(f"[失败] {exc}")
        log_path.write_text("\n".join(lines), encoding="utf-8")
        return 1


def main() -> int:
    if "--selfcheck" in sys.argv:
        return selfcheck()
    app = QApplication(sys.argv)
    app.setApplicationName("WiX GUI")
    icon = icon_path()
    if icon is not None:
        app.setWindowIcon(QIcon(str(icon)))
    ui_font = QFont("Microsoft YaHei UI")
    ui_font.setPointSize(9)
    app.setFont(ui_font)
    window = MainWindow()
    window.show()
    if "--selftest" in sys.argv:
        QTimer.singleShot(1200, app.quit)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
