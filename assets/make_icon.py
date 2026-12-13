# 把生成的图标转成 Windows 可用的 .ico 与 .bmp（Resource Hacker 用）
from pathlib import Path

from PIL import Image

here = Path(__file__).resolve().parent
src = here / "icon_1024.png"
img = Image.open(src).convert("RGBA")
print("源图:", img.size, img.mode)

# --- ICO：Windows 图标需要多尺寸 ---
sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
img.save(here / "wix-gui.ico", format="ICO", sizes=sizes)
print("ico ->", (here / "wix-gui.ico").stat().st_size, "字节")

# --- BMP：32 位 BGRA，占位符中带 alpha ---
for side, name in ((256, "wix-gui_256.bmp"), (1024, "wix-gui_1024.bmp")):
    frame = img.resize((side, side), Image.LANCZOS)
    frame.convert("RGBA").save(here / name, format="BMP")
    print(name, "->", (here / name).stat().st_size, "字节")

# --- 24 位 BMP（部分老工具只认 24 位）---
flat = img.resize((256, 256), Image.LANCZOS).convert("RGB")
flat.save(here / "wix-gui_256_24bit.bmp", format="BMP")
print("wix-gui_256_24bit.bmp ->", (here / "wix-gui_256_24bit.bmp").stat().st_size, "字节")

# 校验
check = Image.open(here / "wix-gui.ico")
print("ico 校验:", check.format, check.size, getattr(check, "n_frames", 1), "帧")
