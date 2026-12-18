"""量一下窗口/各面板的最小宽度，找出 1294 这个下限是从哪来的。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

import main as app_main

app = QApplication(sys.argv)
win = app_main.MainWindow()
win.show()
app.processEvents()
lines = [f"window.minimumSizeHint={win.minimumSizeHint().width()}x{win.minimumSizeHint().height()}"]
lines.append(f"tabs.minimumSizeHint={win.tabs.minimumSizeHint().width()}")
for i in range(win.tabs.count()):
    w = win.tabs.widget(i)
    lines.append(f"tab{i} {win.tabs.tabText(i)} minW={w.minimumSizeHint().width()} minH={w.minimumSizeHint().height()}")
lines.append(f"left(panel0) minW={win.tabs.widget(0).minimumSizeHint().width()}")
grp = win.btn_open_msi.parentWidget()
lines.append(f"groupbox minW={grp.minimumSizeHint().width()}")
for n in ("btn_open_msi", "btn_match_src", "btn_tables", "btn_extract", "btn_patch"):
    b = getattr(win, n, None)
    if b is not None:
        lines.append(f"{n} minW={b.minimumSizeHint().width()} text={b.text()}")
Path(__file__).resolve().parents[1].joinpath("assets", "_minsizes.txt").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
