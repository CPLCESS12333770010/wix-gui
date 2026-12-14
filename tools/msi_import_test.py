# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""反向编辑测试：把本工具编出来的 .msi 读回 Project，再按读出来的信息重新编译。

运行：python tools\\msi_import_test.py   退出码 0 = 通过。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import builder                                    # noqa: E402
import generator                                  # noqa: E402
import msi_import                                 # noqa: E402
from generator import AssocEntry, EnvEntry, FileEntry, Project, RegEntry  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "output" / "msi_import"


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(("  [PASS] " if ok else "  [FAIL] ") + label + (f" —— {detail}" if detail else ""))
    return ok


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    src_dir = OUT / "src"
    exe = src_dir / "Import Demo.exe"
    rtf = src_dir / "data" / "license.rtf"
    rtf.parent.mkdir(parents=True, exist_ok=True)
    exe.write_bytes(b"MZ" + b"\x00" * 512)
    rtf.write_text(r"{\rtf1 test}", encoding="ascii")

    project = Project(
        product_name="Import Demo", manufacturer="Cheng Labs", version="3.0.1",
        scope="perMachine",
        files=[FileEntry(str(exe), shortcut=True),
               FileEntry(str(rtf), relative="data/license.rtf")],
        registry=[RegEntry(root="HKLM", key="Software\\Cheng Labs\\Import Demo",
                           name="Build", value="42", kind="integer")],
        envvars=[EnvEntry(name="IMPORT_DEMO_HOME", value="[INSTALLFOLDER]")],
        assocs=[AssocEntry(ext="impdemo", exe="Import Demo.exe", description="Import Demo")],
        ui_mode="install_dir",
    )
    text = generator.build_wxs_v4(project)
    wxs = OUT / "main.wxs"
    wxs.write_text(text, encoding="utf-8")
    msi = builder.build_msi(wxs, OUT / "source.msi", log=print,
                            extensions=(builder.UI_EXT,))

    print("== 读回 MSI ==")
    back = msi_import.read_msi(msi)
    good = True
    good &= check("产品名", back.product_name == "Import Demo", back.product_name)
    good &= check("厂商", back.manufacturer == "Cheng Labs", back.manufacturer)
    good &= check("版本", back.version == "3.0.1", back.version)
    good &= check("UpgradeCode", back.upgrade_code.upper() == project.upgrade_code.upper())
    good &= check("安装范围", back.scope == "perMachine", back.scope)
    good &= check("文件数", len(back.files) == 2, str(len(back.files)))
    rels = sorted((f.relative or f.name).replace("\\", "/") for f in back.files)
    good &= check("子目录路径", "data/license.rtf" in rels, str(rels))
    good &= check("快捷方式", any(f.shortcut for f in back.files))
    good &= check("注册表", any(r.name == "Build" and r.value == "42" for r in back.registry),
                  str([r.describe() for r in back.registry]))
    good &= check("环境变量", any(e.name == "IMPORT_DEMO_HOME" for e in back.envvars),
                  str([e.describe() for e in back.envvars]))
    good &= check("向导识别", back.ui_mode == "install_dir", back.ui_mode)

    print("== 指定源文件夹后重建 ==")
    hit, miss = msi_import.fill_sources(back, str(src_dir))
    good &= check("源文件匹配", hit == 2 and miss == 0, f"命中 {hit}，缺 {miss}")
    back.assocs = [AssocEntry(ext="impdemo", exe="Import Demo.exe", description="Import Demo")]
    errors = back.validate()
    good &= check("校验通过", not errors, "; ".join(errors))
    again = generator.build_wxs_v4(back)
    (OUT / "again.wxs").write_text(again, encoding="utf-8")
    rebuilt = builder.build_msi(OUT / "again.wxs", OUT / "again.msi", log=print,
                                extensions=(builder.UI_EXT,))
    good &= check("重建 MSI", rebuilt.is_file() and rebuilt.stat().st_size > 20000,
                  f"{rebuilt.stat().st_size:,} 字节")

    print("结果：" + ("全部通过" if good else "有失败项"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
