# 校验 ICO 内含尺寸数量，并生成多尺寸预览图（浅底/深底各一组）
import struct
from pathlib import Path

from PIL import Image

here = Path(__file__).resolve().parent
ico = here / "wix-gui.ico"
raw = ico.read_bytes()
reserved, itype, count = struct.unpack("<HHH", raw[:6])
print("ICO 头:", reserved, itype, "条目数:", count)
for i in range(count):
    off = 6 + i * 16
    w, h, colors, r, planes, bpp, size, offset = struct.unpack("<BBBBHHII", raw[off:off + 16])
    print(f"  #{i+1} {w or 256}x{h or 256} {bpp}bpp {size}字节")

# 预览：把 ico 各尺寸排成一条，分别放浅灰底与深灰底
img = Image.open(here / "icon_1024.png").convert("RGBA")
sizes = [16, 24, 32, 48, 64, 128, 256]
pad = 16
width = sum(sizes) + pad * (len(sizes) + 1)
height = 256 + pad * 2
canvas = Image.new("RGBA", (width, height), (238, 240, 244, 255))
x = pad
for size in sizes:
    thumb = img.resize((size, size), Image.LANCZOS)
    canvas.alpha_composite(thumb, (x, pad + (256 - size) // 2))
    x += size + pad
canvas.save(here / "preview_light.png")

dark = Image.new("RGBA", (width, height), (32, 36, 44, 255))
x = pad
for size in sizes:
    thumb = img.resize((size, size), Image.LANCZOS)
    dark.alpha_composite(thumb, (x, pad + (256 - size) // 2))
    x += size + pad
dark.save(here / "preview_dark.png")
print("预览已生成")
