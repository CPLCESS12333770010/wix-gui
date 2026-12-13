import os, sys
if os.environ.get("SHOT_OFFSCREEN"):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
import main as app_mod

app = QApplication(sys.argv)
app.setFont(QFont("Microsoft YaHei", 9))
win = app_mod.MainWindow()
win.resize(1180, 760)

# 往文件表里填几行演示数据，让截图能看出"递归保留子目录"的效果
from generator import FileEntry
win.entries = [
    FileEntry(r"E:\demo\game.exe", True, ""),
    FileEntry(r"E:\demo\launcher.exe", True, ""),
    FileEntry(r"E:\demo\data\config.json", False, "data/config.json"),
    FileEntry(r"E:\demo\data\maps\level1.bin", False, "data/maps/level1.bin"),
    FileEntry(r"E:\demo\readme.txt", False, "readme.txt"),
]
win.sync_table()
win.edt_name.setText("MyApp")
win.edt_vendor.setText("MyCompany")

win.show()
app.processEvents()
pix = win.grab()
out = os.path.join(ROOT, "assets", "screenshot.png")
ok = pix.save(out, "PNG")
print("saved", ok, out, pix.width(), pix.height(), os.path.getsize(out) if ok else 0)
