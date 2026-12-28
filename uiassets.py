# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""把用户挑的图裁成 MSI 向导要的位图。

MSI 的位图控件只吃 BMP，而且尺寸固定：
  左侧大图 WixUIDialogBmp  = 493 × 312
  顶部横幅 WixUIBannerBmp  = 493 × 58
所以这里按「等比放大到铺满 → 居中裁剪 → 存成 BMP」处理，
用户丢进来 png / jpg / bmp 都行。
"""

from __future__ import annotations

from pathlib import Path

DIALOG_SIZE = (493, 312)
BANNER_SIZE = (493, 58)


def fit_bmp(src: str | Path, dst: str | Path, size: tuple[int, int]) -> Path:
    """把 src 裁成 size 大小并保存为 BMP，返回 dst。"""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage

    src_path = Path(src)
    dst_path = Path(dst)
    img = QImage(str(src_path))
    if img.isNull():
        raise ValueError(f"读不出这张图：{src_path}")

    width, height = size
    scaled = img.scaled(width, height, Qt.KeepAspectRatioByExpanding,
                        Qt.SmoothTransformation)
    left = max(0, (scaled.width() - width) // 2)
    top = max(0, (scaled.height() - height) // 2)
    cropped = scaled.copy(left, top, width, height)

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    if not cropped.save(str(dst_path), "BMP"):
        raise ValueError(f"写不出 BMP：{dst_path}")
    return dst_path


def prepare_ui_images(dialog_src: str | Path | None, banner_src: str | Path | None,
                      out_dir: str | Path) -> tuple[str, str]:
    """按需生成两张位图，返回 (左侧图路径, 横幅路径)，没有的原样返回空串。"""
    out = Path(out_dir)
    dialog = ""
    banner = ""
    if dialog_src:
        dialog = str(fit_bmp(dialog_src, out / "ui-dialog.bmp", DIALOG_SIZE))
    if banner_src:
        banner = str(fit_bmp(banner_src, out / "ui-banner.bmp", BANNER_SIZE))
    return dialog, banner
