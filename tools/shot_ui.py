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

# 第二张：切到"高级选项"页，展示向导 / 注册表 / 环境变量 / 文件关联
win.tabs.setCurrentIndex(1)
reg = [("HKLM", "Software\\MyCompany\\MyApp", "Version", "1.0.0", "string"),
       ("HKCU", "Software\\MyCompany\\MyApp", "Installed", "1", "integer")]
env = [("MYAPP_HOME", "[INSTALLFOLDER]", "系统", "否"),
       ("PATH", "[INSTALLFOLDER]bin", "用户", "是")]
assoc = [(".myapp", "MyApp.exe", "MyApp 工程文件")]
for table, rows in ((win.tbl_reg, reg), (win.tbl_env, env), (win.tbl_assoc, assoc)):
    table.setRowCount(0)
    for row in rows:
        index = table.rowCount()
        table.insertRow(index)
        for col, text in enumerate(row):
            from PySide6.QtWidgets import QTableWidgetItem
            table.setItem(index, col, QTableWidgetItem(text))
app.processEvents()
pix2 = win.grab()
out2 = os.path.join(ROOT, "assets", "screenshot-advanced.png")
ok2 = pix2.save(out2, "PNG")
print("saved", ok2, out2, pix2.width(), pix2.height(),
      os.path.getsize(out2) if ok2 else 0)

# 第三张：XML 预览页（含导入/另存为按钮）
from generator import Project
demo = Project(product_name="MyApp", manufacturer="MyCompany", version="1.0.0",
               upgrade_code=win.edt_upgrade.text(), scope="perMachine",
               files=list(win.entries), ui_mode="install_dir")
win.preview.setPlainText(app_mod.generator.build_wxs_v4(demo))
win.tabs.setCurrentIndex(2)
app.processEvents()
pix3 = win.grab()
out3 = os.path.join(ROOT, "assets", "screenshot-preview.png")
ok3 = pix3.save(out3, "PNG")
print("saved", ok3, out3, pix3.width(), pix3.height(),
      os.path.getsize(out3) if ok3 else 0)
