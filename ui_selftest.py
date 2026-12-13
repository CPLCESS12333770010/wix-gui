# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""UI 层功能自测：离屏启动窗口，模拟点按钮，验证生成与构建链路。

python ui_selftest.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

import main as appmod
from generator import FileEntry

HERE = Path(__file__).resolve().parent
OUT = HERE / "output"

messages: list[tuple[str, str]] = []


def fake_information(parent, title, text, *a, **kw):      # noqa: ANN001
    messages.append(("info", f"{title} | {text}"))
    return QMessageBox.Ok


def fake_critical(parent, title, text, *a, **kw):         # noqa: ANN001
    messages.append(("critical", f"{title} | {text}"))
    return QMessageBox.Ok


def fake_warning(parent, title, text, *a, **kw):         # noqa: ANN001
    messages.append(("warning", f"{title} | {text}"))
    return QMessageBox.Ok


def main() -> int:
    QMessageBox.information = staticmethod(fake_information)
    QMessageBox.critical = staticmethod(fake_critical)
    QMessageBox.warning = staticmethod(fake_warning)

    app = QApplication(sys.argv)
    win = appmod.MainWindow()
    win.show()

    payload = OUT / "payload" / "hello.exe"
    payload.parent.mkdir(parents=True, exist_ok=True)
    payload.write_bytes(b"MZ" + b"\x00" * 512)
    win.entries = [FileEntry(str(payload), shortcut=True), FileEntry(str(HERE / "README.md"))]
    win.sync_table()

    win.edt_name.setText("UI 自测产品")
    win.edt_vendor.setText("Cheng Labs")
    win.edt_version.setText("2.3.1")
    win.edt_msiname.setText("ui_selftest")

    print("== 步骤1：生成 wxs ==")
    win.on_generate_wxs()
    wxs = OUT / "main.wxs"
    print("wxs 存在:", wxs.is_file(), "大小:", wxs.stat().st_size if wxs.is_file() else 0)
    print("wxs 含产品名:", "UI 自测产品" in wxs.read_text(encoding="utf-8"))

    print("== 步骤2：构建 MSI（异步） ==")
    win.on_build()

    loop = QEventLoop()
    deadline = QTimer()
    deadline.setSingleShot(True)
    deadline.timeout.connect(loop.quit)
    deadline.start(180_000)

    def poll() -> None:
        if win.worker is None:
            loop.quit()
        else:
            QTimer.singleShot(500, poll)

    QTimer.singleShot(500, poll)
    loop.exec()

    msi = OUT / "ui_selftest.msi"
    print("构建线程结束:", win.worker is None)
    print("msi 存在:", msi.is_file(), "大小:", msi.stat().st_size if msi.is_file() else 0)
    print("弹窗:", messages)

    ok = msi.is_file() and msi.stat().st_size > 0
    print("结果:", "通过" if ok else "失败")
    win.close()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
