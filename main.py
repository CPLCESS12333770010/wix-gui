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
import zipfile
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout,
    QFrame, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QPlainTextEdit, QScrollArea, QSizePolicy, QSpinBox,
    QSplitter, QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import builder
import generator
import msi_import
import patch
import uiassets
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

    def __init__(self, project: Project, out_dir: Path, msi_stem: str) -> None:
        super().__init__()
        self.project = project
        self.out_dir = out_dir
        self.msi_stem = msi_stem

    def run(self) -> None:  # noqa: D102
        try:
            project = self.project
            syntax = builder.wxs_syntax(refresh=True)
            if project.ui_mode != "none":
                # 用户给的图先裁成 MSI 要的 493×312 / 493×58 BMP
                dialog_bmp, banner_bmp = uiassets.prepare_ui_images(
                    project.dialog_bmp, project.banner_bmp, self.out_dir)
                project.dialog_bmp, project.banner_bmp = dialog_bmp, banner_bmp
            text = (generator.build_wxs_v3(project) if syntax == "v3"
                    else generator.build_wxs_v4(project))
            wxs = self.out_dir / "main.wxs"
            wxs.write_text(text, encoding="utf-8")
            self.log_line.emit(f"[OK] 已生成 {wxs}（{syntax} 语法）")

            extensions: tuple[str, ...] = ()
            if project.ui_mode != "none" and syntax != "v3":
                extensions = (builder.UI_EXT,)
            loc = None
            wxl_text = generator.build_wxl(project)
            if wxl_text:
                loc = self.out_dir / "ui.wxl"
                loc.write_text(wxl_text, encoding="utf-8")
                self.log_line.emit(f"[OK] 界面文案 {loc.name}（自定义标题）")
            msi = self.out_dir / f"{self.msi_stem}.msi"
            builder.build_msi(wxs, msi, log=self.log_line.emit,
                              extensions=extensions, loc=loc)
            self.log_line.emit(f"[OK] MSI：{msi}")

            if project.bundle:
                if syntax == "v3":
                    self.log_line.emit("[警告] WiX v3 不支持引导包，已跳过 .exe。")
                else:
                    bwxs = self.out_dir / "bundle.wxs"
                    bwxs.write_text(generator.build_bundle_wxs(project, msi.name),
                                    encoding="utf-8")
                    exe = self.out_dir / f"{self.msi_stem}-setup.exe"
                    builder.build_bundle(bwxs, exe, log=self.log_line.emit)
                    self.log_line.emit(f"[OK] 引导安装包：{exe}")
            self.done.emit(True, str(msi))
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
        self.last_msi_path: str | None = None
        self.worker: BuildWorker | None = None
        self._license_rtf = ""

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        splitter = QSplitter(Qt.Horizontal)
        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(0)
        left_lay.addWidget(self._build_product_panel(), 0)
        left_lay.addStretch(1)
        splitter.addWidget(left)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_files_panel(), "安装文件")
        self.tabs.addTab(self._build_advanced_panel(), "高级选项")
        self.tabs.addTab(self._build_preview_panel(), "XML 预览")
        splitter.addWidget(self.tabs)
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

        self.cmb_upgrade = QComboBox()
        self.cmb_upgrade.addItem("阻止降级（默认，装旧版本会报错）", "block")
        self.cmb_upgrade.addItem("允许同版本重装（修好安装用）", "same")
        self.cmb_upgrade.addItem("允许降级覆盖（测试阶段方便）", "downgrade")

        form.addRow("产品名称", self.edt_name)
        form.addRow("厂商 / 作者", self.edt_vendor)
        form.addRow("版本号", self.edt_version)
        form.addRow("UpgradeCode", guid_row)
        form.addRow("安装目录名", self.edt_dirname)
        form.addRow("安装范围", self.cmb_scope)
        form.addRow("版本迁移", self.cmb_upgrade)
        form.addRow("输出 MSI 名", self.edt_msiname)

        hint = QLabel("UpgradeCode 是升级识别码，发布后要一直保持不变；\n"
                      "产品名 / 版本可以随时改。")
        hint.setWordWrap(True)
        hint.setStyleSheet("color:#666; font-size:11px;")
        form.addRow("", hint)
        return box

    # ---------- 高级选项 ----------
    def _build_preview_panel(self) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 8, 8, 8)
        bar = QHBoxLayout()
        btn_refresh = QPushButton("刷新预览")
        btn_refresh.clicked.connect(self.on_refresh_preview)
        btn_import = QPushButton("从 .wxs 导入…")
        btn_import.clicked.connect(self.on_load_wxs)
        btn_export = QPushButton("另存为 .wxs…")
        btn_export.clicked.connect(self.on_save_wxs)
        for btn in (btn_refresh, btn_import, btn_export):
            bar.addWidget(btn)
        bar.addStretch(1)
        self.lbl_preview = QLabel("预览是按当前填写内容生成的 WiX 源码；改完再点刷新。")
        self.lbl_preview.setStyleSheet("color:#666; font-size:11px;")
        bar.addWidget(self.lbl_preview)
        lay.addLayout(bar)

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)
        mono.setPointSize(9)
        self.preview.setFont(mono)
        self.preview.setLineWrapMode(QPlainTextEdit.NoWrap)
        lay.addWidget(self.preview, 1)
        return box

    def on_refresh_preview(self) -> None:
        self.read_shortcut_flags()
        project = self.collect_project()
        if project is None:
            return
        syntax = builder.wxs_syntax()
        text = (generator.build_wxs_v3(project) if syntax == "v3"
                else generator.build_wxs_v4(project))
        self.preview.setPlainText(text)
        self.tabs.setCurrentIndex(2)
        self.write(f"[OK] 预览已刷新（{syntax} 语法，{len(text.splitlines())} 行）")

    def on_load_wxs(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入 WiX 源文件", str(HERE),
                                              "WiX 源文件 (*.wxs)")
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
            project = generator.parse_wxs(text)
        except Exception as exc:                      # noqa: BLE001
            QMessageBox.critical(self, "解析失败", str(exc))
            return
        self.apply_project(project)
        self.preview.setPlainText(text)
        self.tabs.setCurrentIndex(0)
        self.write(f"[OK] 已导入 {path}：{len(project.files)} 个文件、"
                   f"{len(project.registry)} 条注册表、{len(project.envvars)} 条环境变量")

    def on_save_wxs(self) -> None:
        self.read_shortcut_flags()
        project = self.collect_project()
        if project is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "另存为 .wxs", str(HERE / "main.wxs"),
                                              "WiX 源文件 (*.wxs)")
        if not path:
            return
        syntax = builder.wxs_syntax()
        text = (generator.build_wxs_v3(project) if syntax == "v3"
                else generator.build_wxs_v4(project))
        Path(path).write_text(text, encoding="utf-8")
        self.write(f"[OK] 已保存 {path}（{syntax} 语法）")

    def apply_project(self, project: Project) -> None:
        """把 Project 灌回界面（导入 .wxs / 载入工程共用）。"""
        self.edt_name.setText(project.product_name)
        self.edt_vendor.setText(project.manufacturer)
        self.edt_version.setText(project.version)
        self.edt_upgrade.setText(project.upgrade_code)
        self.edt_dirname.setText(project.install_dir_name)
        index = self.cmb_scope.findData(project.scope)
        if index >= 0:
            self.cmb_scope.setCurrentIndex(index)
        index = self.cmb_upgrade.findData(project.upgrade_policy)
        if index >= 0:
            self.cmb_upgrade.setCurrentIndex(index)
        index = self.cmb_ui.findData(project.ui_mode)
        self.cmb_ui.setCurrentIndex(index if index >= 0 else 0)
        self.chk_bundle.setChecked(project.bundle)
        self._license_rtf = project.license_rtf
        self.edt_title.setText(project.welcome_title)
        self._dialog_bmp = project.dialog_bmp
        self._banner_bmp = project.banner_bmp
        self.lbl_dialog_bmp.setText(f"左侧大图：{project.dialog_bmp}"
                                    if project.dialog_bmp
                                    else "左侧大图：未选择（用 WiX 默认图）｜493×312")
        self.lbl_banner_bmp.setText(f"顶部横幅：{project.banner_bmp}"
                                    if project.banner_bmp
                                    else "顶部横幅：未选择（用 WiX 默认图）｜493×58")
        self.lbl_rtf.setText(f"许可协议 RTF：{project.license_rtf}" if project.license_rtf
                             else "许可协议 RTF：未选择（用默认占位文本）")
        self.entries = list(project.files)
        self.sync_table()

        self.tbl_reg.setRowCount(0)
        for item in project.registry:
            index = self.tbl_reg.rowCount()
            self.tbl_reg.insertRow(index)
            for col, text in enumerate([item.root, item.key, item.name, item.value, item.kind]):
                self.tbl_reg.setItem(index, col, QTableWidgetItem(text))
        self.tbl_env.setRowCount(0)
        for item in project.envvars:
            index = self.tbl_env.rowCount()
            self.tbl_env.insertRow(index)
            for col, text in enumerate([item.name, item.value,
                                        "系统" if item.system else "用户",
                                        "是" if item.append else "否"]):
                self.tbl_env.setItem(index, col, QTableWidgetItem(text))
        self.tbl_assoc.setRowCount(0)
        for item in project.assocs:
            index = self.tbl_assoc.rowCount()
            self.tbl_assoc.insertRow(index)
            for col, text in enumerate([item.ext, item.exe, item.description]):
                self.tbl_assoc.setItem(index, col, QTableWidgetItem(text))

    def _mini_table(self, headers: list[str]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().setVisible(False)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setMinimumSectionSize(90)
        # 高度固定在 3 行左右：不给拉伸，窗口变矮时也不会把上面的分组挤扁
        table.setFixedHeight(118)
        table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        return table

    def _table_buttons(self, table: QTableWidget, sample: list[str]) -> QWidget:
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)

        def add_row() -> None:
            index = table.rowCount()
            table.insertRow(index)
            for col, text in enumerate(sample):
                table.setItem(index, col, QTableWidgetItem(text))

        def del_row() -> None:
            rows = sorted({i.row() for i in table.selectedIndexes()}, reverse=True)
            for r in rows:
                table.removeRow(r)

        btn_add = QPushButton("添加行")
        btn_add.clicked.connect(add_row)
        btn_del = QPushButton("删除选中")
        btn_del.clicked.connect(del_row)
        lay.addWidget(btn_add)
        lay.addWidget(btn_del)
        lay.addStretch(1)
        return row

    def _build_advanced_panel(self) -> QWidget:
        inner = QWidget()
        box = inner
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        ui_row = QHBoxLayout()
        ui_row.addWidget(QLabel("安装界面："))
        self.cmb_ui = QComboBox()
        self.cmb_ui.addItem("无（静默安装，不弹向导）", "none")
        self.cmb_ui.addItem("安装向导：欢迎 → 许可 → 选目录", "install_dir")
        self.cmb_ui.addItem("安装向导：欢迎 → 许可 → 位置 + 功能树（支持更改/修复/删除）",
                            "feature_tree")
        self.cmb_ui.setCurrentIndex(2)
        ui_row.addWidget(self.cmb_ui, 1)
        lay.addLayout(ui_row)

        title_row = QHBoxLayout()
        title_row.addWidget(QLabel("欢迎页标题："))
        self.edt_title = QLineEdit()
        self.edt_title.setPlaceholderText("留空 = 默认「欢迎使用 [ProductName] 安装向导」")
        title_row.addWidget(self.edt_title, 1)
        lay.addLayout(title_row)

        bmp_row = QHBoxLayout()
        self._dialog_bmp = ""
        self._banner_bmp = ""
        self.lbl_dialog_bmp = QLabel("左侧大图：未选择（用 WiX 默认图）｜493×312")
        self.lbl_dialog_bmp.setWordWrap(True)
        btn_dialog = QPushButton("选择…")
        btn_dialog.clicked.connect(self.on_pick_dialog_bmp)
        bmp_row.addWidget(self.lbl_dialog_bmp, 1)
        bmp_row.addWidget(btn_dialog)
        lay.addLayout(bmp_row)

        banner_row = QHBoxLayout()
        self.lbl_banner_bmp = QLabel("顶部横幅：未选择（用 WiX 默认图）｜493×58")
        self.lbl_banner_bmp.setWordWrap(True)
        btn_banner = QPushButton("选择…")
        btn_banner.clicked.connect(self.on_pick_banner_bmp)
        banner_row.addWidget(self.lbl_banner_bmp, 1)
        banner_row.addWidget(btn_banner)
        lay.addLayout(banner_row)

        rtf_row = QHBoxLayout()
        self.lbl_rtf = QLabel("许可协议 RTF：未选择（用默认占位文本）")
        self.lbl_rtf.setWordWrap(True)
        btn_rtf = QPushButton("选择 RTF…")
        btn_rtf.clicked.connect(self.on_pick_rtf)
        rtf_row.addWidget(self.lbl_rtf, 1)
        rtf_row.addWidget(btn_rtf)
        lay.addLayout(rtf_row)

        self.chk_bundle = QCheckBox("同时产出 .exe 引导安装包（Burn，需 WiX v4+）")
        lay.addWidget(self.chk_bundle)

        # ---- 现成安装包 & 增量补丁 ----
        grp_msi = QGroupBox("已有安装包 / 升级补丁")
        gl = QVBoxLayout(grp_msi)
        gl.setContentsMargins(6, 6, 6, 6)
        row1 = QHBoxLayout()
        self.btn_open_msi = QPushButton("打开现成 .msi…")
        self.btn_open_msi.clicked.connect(self.on_import_msi)
        self.btn_match_src = QPushButton("匹配源文件夹…")
        self.btn_match_src.setEnabled(False)
        self.btn_match_src.clicked.connect(self.on_match_sources)
        row1.addWidget(self.btn_open_msi)
        row1.addWidget(self.btn_match_src)
        row1.addStretch(1)
        gl.addLayout(row1)
        row2 = QHBoxLayout()
        self.btn_tables = QPushButton("表编辑器 / 变换…")
        self.btn_tables.setToolTip("像 Orca 一样直接改 MSI 任意表，或生成 .mst 变换")
        self.btn_tables.clicked.connect(self.on_open_table_editor)
        self.btn_extract = QPushButton("解包 .msi…")
        self.btn_extract.setToolTip("把安装包里的文件原样提取到指定目录（管理安装，不需要管理员）")
        self.btn_extract.clicked.connect(self.on_extract_msi)
        layer = QHBoxLayout()
        layer.addWidget(self.btn_tables)
        layer.addWidget(self.btn_extract)
        layer.addStretch(1)
        gl.addLayout(layer)
        row2 = QHBoxLayout()
        self.btn_patch = QPushButton("生成增量补丁 .msp…")
        self.btn_patch.setToolTip("拿上次的 MSI 做基线，当前工程当新版本，产出增量补丁")
        self.btn_patch.clicked.connect(self.on_make_patch)
        row2.addWidget(self.btn_patch)
        row2.addWidget(QLabel("补丁序号"))
        self.spn_seq = QSpinBox()
        self.spn_seq.setRange(0, 999)
        self.spn_seq.setValue(1)
        self.spn_seq.setToolTip("写在 PatchFamily 版本第 4 段（MsiPatchSequence）："
                               "数值大的补丁取代小的，多个补丁靠它排序")
        row2.addWidget(self.spn_seq)
        row2.addStretch(1)
        gl.addLayout(row2)
        hint = QLabel("反解回来的文件只有路径没有源文件，点「匹配源文件夹」指向程序目录即可。")
        hint.setStyleSheet("color:#666; font-size:11px;")
        hint.setWordWrap(True)
        gl.addWidget(hint)
        lay.addWidget(grp_msi)

        lay.addWidget(QLabel("注册表写入"))
        self.tbl_reg = self._mini_table(["根键", "键路径", "值名", "值", "类型"])
        lay.addWidget(self.tbl_reg)
        lay.addWidget(self._table_buttons(
            self.tbl_reg, ["HKLM", "Software\\MyCompany\\MyApp", "Version", "1.0.0", "string"]))

        lay.addWidget(QLabel("环境变量"))
        self.tbl_env = self._mini_table(["名称", "值", "级别（用户/系统）", "追加到 PATH"])
        lay.addWidget(self.tbl_env)
        lay.addWidget(self._table_buttons(
            self.tbl_env, ["MYAPP_HOME", "[INSTALLFOLDER]", "用户", "否"]))

        lay.addWidget(QLabel("文件关联（扩展名 → 程序）"))
        self.tbl_assoc = self._mini_table(["扩展名", "目标 exe（安装相对路径）", "描述"])
        lay.addWidget(self.tbl_assoc)
        lay.addWidget(self._table_buttons(
            self.tbl_assoc, [".myext", "MyApp.exe", "MyApp 文档"]))
        lay.addStretch(1)

        # 内容比窗口高时靠滚动条，而不是把控件压到一起（压扁会出现按钮互相重叠）
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setWidget(inner)
        scroll.verticalScrollBar().setValue(0)
        return scroll

    def on_import_msi(self) -> None:
        """打开现成 MSI，反解回界面（文件源路径需要再匹配）。"""
        path, _ = QFileDialog.getOpenFileName(self, "打开现成安装包", str(HERE),
                                              "Windows 安装包 (*.msi)")
        if not path:
            return
        try:
            project = msi_import.read_msi(path)
        except Exception as exc:                      # noqa: BLE001
            QMessageBox.critical(self, "读取失败", str(exc))
            return
        self.apply_project(project)
        self.btn_match_src.setEnabled(True)
        self.tabs.setCurrentIndex(0)
        self.write(f"[OK] 已反解 {Path(path).name}：{project.product_name} "
                   f"{project.version}，{len(project.files)} 个文件、"
                   f"{len(project.registry)} 条注册表")
        self.write("[提示] 源文件还没对上，点「匹配源文件夹…」选程序目录。")

    def on_match_sources(self) -> None:
        """把反解出来的文件名在指定文件夹里找回来。"""
        folder = QFileDialog.getExistingDirectory(self, "选择装有这些文件的文件夹", str(HERE))
        if not folder:
            return
        self.read_shortcut_flags()
        project = self.collect_project()
        if project is None:
            return
        hit, miss = msi_import.fill_sources(project, folder)
        self.apply_project(project)
        self.write(f"[OK] 源文件匹配：命中 {hit}，缺 {miss}")
        if miss:
            self.write("[警告] 还有文件没找到，编译前要手工指定或补上文件。")

    def on_open_table_editor(self) -> None:
        """Orca 式表编辑器：改任意表、生成 .mst。"""
        from table_editor import TableEditorDialog
        dialog = TableEditorDialog(self.last_msi_path, log=self.write, parent=self)
        dialog.exec()

    def on_extract_msi(self) -> None:
        """把 MSI 里的文件解包出来（msiexec /a，不需要管理员）。"""
        path, _ = QFileDialog.getOpenFileName(self, "选择要解包的安装包", str(HERE),
                                              "Windows 安装包 (*.msi)")
        if not path:
            return
        folder = QFileDialog.getExistingDirectory(self, "解包到哪个目录", str(HERE))
        if not folder:
            return
        try:
            count, total = msi_import.extract_msi(path, folder, log=self.write)
        except Exception as exc:                      # noqa: BLE001
            self.write(f"[错误] {exc}")
            QMessageBox.critical(self, "解包失败", str(exc))
            return
        filled = ""
        if self.entries:
            # 顺手把解出来的文件当源文件，省得再点一次「匹配源文件夹」
            try:
                project = self.collect_project()
                if project is not None:
                    hit, miss = msi_import.fill_sources(project, folder)
                    if hit:
                        self.apply_project(project)
                        filled = f"\n已自动把 {hit} 个源文件指向解包目录" + (
                            f"（{miss} 个没对上）" if miss else "")
            except Exception:                            # noqa: BLE001
                pass
        QMessageBox.information(self, "解包完成",
                                f"已解出 {count} 个文件（{total:,} 字节）到：\n{folder}{filled}")

    def on_make_patch(self) -> None:
        """拿旧 MSI 当基线，把当前工程当新版本，打一个 .msp 增量补丁。"""
        self.read_shortcut_flags()
        project = self.collect_project()
        if project is None:
            return
        baseline, _ = QFileDialog.getOpenFileName(
            self, "选择上一个版本的 MSI（补丁基线）", str(HERE), "Windows 安装包 (*.msi)")
        if not baseline:
            return
        default = HERE / f"{project.product_name or 'patch'}-{project.version}.msp"
        out, _ = QFileDialog.getSaveFileName(self, "补丁保存到", str(default),
                                             "增量补丁 (*.msp)")
        if not out:
            return
        self.write(f"[信息] 基线 {baseline}")
        try:
            msp = patch.build_patch_for_project(
                project, baseline, out, sequence=self.spn_seq.value(),
                out_dir=DEFAULT_OUT / "patch", log=self.write)
        except Exception as exc:                      # noqa: BLE001
            self.write(f"[错误] {exc}")
            QMessageBox.critical(self, "补丁生成失败", str(exc))
            return
        self.write(f"[OK] 增量补丁：{msp}")
        QMessageBox.information(self, "完成", f"已生成增量补丁：\n{msp}")

    def on_pick_rtf(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "选择许可协议文件", str(HERE),
                                              "RTF 文档 (*.rtf)")
        if not path:
            return
        self._license_rtf = path
        self.lbl_rtf.setText(f"许可协议 RTF：{path}")

    def on_pick_dialog_bmp(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择欢迎页左侧图（会裁成 493×312）", str(HERE),
            "图片 (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        self._dialog_bmp = path
        self.lbl_dialog_bmp.setText(f"左侧大图：{path}（构建时裁成 493×312 BMP）")

    def on_pick_banner_bmp(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择顶部横幅（会裁成 493×58）", str(HERE),
            "图片 (*.png *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        self._banner_bmp = path
        self.lbl_banner_bmp.setText(f"顶部横幅：{path}（构建时裁成 493×58 BMP）")

    @staticmethod
    def _cell(table: QTableWidget, row: int, col: int) -> str:
        item = table.item(row, col)
        return item.text().strip() if item is not None else ""

    def read_registry(self) -> list[generator.RegEntry]:
        items = []
        for row in range(self.tbl_reg.rowCount()):
            key = self._cell(self.tbl_reg, row, 1)
            if not key:
                continue
            root = (self._cell(self.tbl_reg, row, 0) or "HKLM").upper()
            kind = (self._cell(self.tbl_reg, row, 4) or "string").lower()
            items.append(generator.RegEntry(root=root, key=key,
                                            name=self._cell(self.tbl_reg, row, 2),
                                            value=self._cell(self.tbl_reg, row, 3),
                                            kind=kind))
        return items

    def read_envvars(self) -> list[generator.EnvEntry]:
        items = []
        for row in range(self.tbl_env.rowCount()):
            name = self._cell(self.tbl_env, row, 0)
            if not name:
                continue
            level = self._cell(self.tbl_env, row, 2)
            append = self._cell(self.tbl_env, row, 3)
            items.append(generator.EnvEntry(
                name=name, value=self._cell(self.tbl_env, row, 1),
                system=("用户" not in level),
                append=append in ("是", "yes", "true", "1", "Y", "y")))
        return items

    def read_assocs(self) -> list[generator.AssocEntry]:
        items = []
        for row in range(self.tbl_assoc.rowCount()):
            ext = self._cell(self.tbl_assoc, row, 0).lstrip(".")
            if not ext:
                continue
            items.append(generator.AssocEntry(ext=ext,
                                              exe=self._cell(self.tbl_assoc, row, 1),
                                              description=self._cell(self.tbl_assoc, row, 2)))
        return items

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
        btn_zip = QPushButton("导出绿色版 ZIP")
        btn_zip.clicked.connect(self.on_export_zip)
        btn_save = QPushButton("保存工程…")
        btn_save.clicked.connect(self.on_save_project)
        btn_load = QPushButton("载入工程…")
        btn_load.clicked.connect(self.on_load_project)
        btn_wxs_load = QPushButton("导入 .wxs…")
        btn_wxs_load.clicked.connect(self.on_load_wxs)
        btn_clear = QPushButton("清空日志")
        btn_clear.clicked.connect(lambda: self.log.clear())

        for btn in (self.btn_wxs, self.btn_msi, btn_open, btn_zip, btn_wxs_load,
                    btn_save, btn_load):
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
            ui_mode=self.cmb_ui.currentData() or "none",
            license_rtf=self._license_rtf,
            registry=self.read_registry(),
            envvars=self.read_envvars(),
            assocs=self.read_assocs(),
            bundle=self.chk_bundle.isChecked(),
            upgrade_policy=self.cmb_upgrade.currentData(),
            welcome_title=self.edt_title.text().strip(),
            dialog_bmp=self._dialog_bmp,
            banner_bmp=self._banner_bmp,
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
        self.preview.setPlainText(text)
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
        msi_stem = self.edt_msiname.text().strip() or "installer"
        msi_path = out_dir / f"{msi_stem}.msi"

        self.write("=" * 60)
        self.worker = BuildWorker(project, out_dir, msi_stem)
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
            self.last_msi_path = payload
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

    def on_export_zip(self) -> None:
        """把当前文件表按安装目录结构打成 zip —— 解压即用的绿色版。"""
        self.read_shortcut_flags()
        if not self.entries:
            QMessageBox.warning(self, "没有文件", "请先添加要打包的文件。")
            return
        missing = [e.source for e in self.entries if not os.path.isfile(e.source)]
        if missing:
            QMessageBox.warning(self, "源文件缺失",
                                "这些文件已不存在：\n" + "\n".join(missing[:8]))
            return
        default_name = f"{self.edt_name.text().strip() or 'app'}-"
        default_name += f"{self.edt_version.text().strip() or '1.0.0'}-portable.zip"
        path, _ = QFileDialog.getSaveFileName(self, "导出绿色版", str(HERE / default_name),
                                              "ZIP 压缩包 (*.zip)")
        if not path:
            return
        try:
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
                used: set[str] = set()
                for entry in self.entries:
                    name = (entry.relative or entry.name).replace("\\", "/").lstrip("/")
                    if name in used:
                        continue
                    used.add(name)
                    zf.write(entry.source, name)
                zf.writestr("说明.txt",
                            f"{self.edt_name.text()} {self.edt_version.text()}\r\n"
                            "绿色版：解压后直接运行目录里的程序，无需安装。\r\n")
        except Exception as exc:                      # noqa: BLE001
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        size = os.path.getsize(path) / 1024 / 1024
        self.write(f"[OK] 已导出绿色版：{path}（{size:,.1f} MB，{len(self.entries)} 个文件）")
        self.statusBar().showMessage(f"已导出绿色版：{path}")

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
            "ui_mode": self.cmb_ui.currentData() or "none",
            "license_rtf": self._license_rtf,
            "welcome_title": self.edt_title.text(),
            "dialog_bmp": self._dialog_bmp,
            "banner_bmp": self._banner_bmp,
            "bundle": self.chk_bundle.isChecked(),
            "upgrade_policy": self.cmb_upgrade.currentData(),
            "registry": [vars(r) for r in self.read_registry()],
            "envvars": [vars(v) for v in self.read_envvars()],
            "assocs": [vars(a) for a in self.read_assocs()],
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
        self.edt_msiname.setText(str(data.get("msi_name", "installer")))

        project = Project(
            product_name=str(data.get("product_name", "")),
            manufacturer=str(data.get("manufacturer", "")),
            version=str(data.get("version", "")),
            upgrade_code=str(data.get("upgrade_code", "")),
            install_dir_name=str(data.get("install_dir_name", "")),
            scope=str(data.get("scope", "perMachine")),
            files=entries,
            ui_mode=str(data.get("ui_mode", "install_dir")),
            license_rtf=str(data.get("license_rtf") or ""),
            welcome_title=str(data.get("welcome_title") or ""),
            dialog_bmp=str(data.get("dialog_bmp") or ""),
            banner_bmp=str(data.get("banner_bmp") or ""),
            bundle=bool(data.get("bundle", False)),
            upgrade_policy=str(data.get("upgrade_policy", "block")),
        )
        for item in data.get("registry") or []:
            if isinstance(item, dict):
                project.registry.append(generator.RegEntry(
                    root=str(item.get("root", "HKLM")), key=str(item.get("key", "")),
                    name=str(item.get("name", "")), value=str(item.get("value", "")),
                    kind=str(item.get("kind", "string"))))
        for item in data.get("envvars") or []:
            if isinstance(item, dict):
                project.envvars.append(generator.EnvEntry(
                    name=str(item.get("name", "")), value=str(item.get("value", "")),
                    system=bool(item.get("system", True)),
                    append=bool(item.get("append", False))))
        for item in data.get("assocs") or []:
            if isinstance(item, dict):
                project.assocs.append(generator.AssocEntry(
                    ext=str(item.get("ext", "")), exe=str(item.get("exe", "")),
                    description=str(item.get("description", ""))))

        self.apply_project(project)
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
