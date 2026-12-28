# -*- coding: utf-8 -*-
"""验证：自定义欢迎页标题 + 左侧图 + 顶部横幅，进到 MSI 里生效。"""
import sys
from pathlib import Path
sys.path.insert(0, r"E:\tc\wix-gui")
import generator, builder, uiassets, msi_import

out = Path(r"E:\tc\wix-gui\output\titleimg")
out.mkdir(parents=True, exist_ok=True)
exe = out / "demo.exe"
exe.write_bytes(b"MZ" + b"\0" * 100)

# 造两张源图（故意用非常规尺寸，验证会被裁到标准大小）
from PySide6.QtGui import QImage
for name, size in (("src-dialog.png", (900, 600)), ("src-banner.png", (1200, 300))):
    img = QImage(*size, QImage.Format_RGB32)
    img.fill(0xFF3366CC)
    img.save(str(out / name), "PNG")

dialog_bmp, banner_bmp = uiassets.prepare_ui_images(
    out / "src-dialog.png", out / "src-banner.png", out)

for p, want in ((dialog_bmp, (493, 312)), (banner_bmp, (493, 58))):
    im = QImage(p)
    print(f"  {Path(p).name}: {im.width()}x{im.height()} (要 {want[0]}x{want[1]}) "
          f"{'OK' if (im.width(), im.height()) == want else '错'}")

p = generator.Project(
    product_name="标题演示", manufacturer="Cheng Labs", version="1.0.0",
    upgrade_code="{AAAAAAAA-BBBB-CCCC-DDDD-FFFFFFFFFFFF}",
    install_dir_name="TitleDemo", scope="perMachine",
    files=[generator.FileEntry(source=str(exe), relative="demo.exe", shortcut=True)],
    ui_mode="feature_tree",
    welcome_title="欢迎安装 标题演示 1.0",
    dialog_bmp=dialog_bmp, banner_bmp=banner_bmp,
)
wxs = out / "main.wxs"
wxs.write_text(generator.build_wxs_v4(p), encoding="utf-8")
wxl_text = generator.build_wxl(p)
wxl = out / "ui.wxl"
wxl.write_text(wxl_text, encoding="utf-8")
print("  wxl:", "有" if wxl_text else "无")

msi = out / "titleimg.msi"
builder.build_msi(wxs, msi, log=lambda s: None, extensions=(builder.UI_EXT,), loc=wxl)
print(f"  构建成功 {msi.stat().st_size:,} 字节")

db = msi_import._open_db(msi)
try:
    rows = msi_import._query(db, "SELECT `Dialog_`,`Control`,`Text` FROM `Control` "
                                 "WHERE `Control`='Title'", 3)
    for dlg, ctrl, text in rows:
        if ctrl == "Title":
            print(f"  {dlg}.{ctrl} = {text}")
    bins = msi_import._query_optional(db, "SELECT `Name` FROM `Binary`", 1)
    print("  Binary 表条目数:", len(bins))
finally:
    msi_import._msi.MsiCloseHandle(db)

# 反解回来能不能带上图片路径
back = generator.parse_wxs(wxs.read_text(encoding="utf-8"))
print("  反解：dialog_bmp =", Path(back.dialog_bmp).name,
      "| banner_bmp =", Path(back.banner_bmp).name,
      "| ui_mode =", back.ui_mode)
