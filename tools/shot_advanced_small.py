"""在 1160x900 这种偏小的窗口里截「高级选项」页，检查控件是否重叠。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

import main as app_main


def main() -> int:
    app = QApplication(sys.argv)
    win = app_main.MainWindow()
    win.tabs.setCurrentIndex(1)
    win.show()
    for w, h in ((1512, 950), (1240, 860)):
        win.resize(w, h)
        app.processEvents()
        for _ in range(6):
            app.processEvents()
        out = Path(__file__).resolve().parents[1] / "assets" / f"shot-advanced-{w}x{h}.png"
        win.grab().save(str(out))
        print(f"[OK] {out} {win.size().width()}x{win.size().height()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
