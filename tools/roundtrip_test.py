# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""往返测试：Project → .wxs → 再解析回 Project → 再编译。

运行：python tools\\roundtrip_test.py   退出码 0 = 通过。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import builder                                    # noqa: E402
import generator                                  # noqa: E402
from generator import AssocEntry, EnvEntry, FileEntry, Project, RegEntry  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "output" / "roundtrip"


def make_project() -> Project:
    OUT.mkdir(parents=True, exist_ok=True)
    payload = OUT / "payload" / "Round.exe"
    payload.parent.mkdir(parents=True, exist_ok=True)
    payload.write_bytes(b"MZ" + b"\x00" * 512)
    extra = OUT / "payload" / "data" / "maps" / "level1.bin"
    extra.parent.mkdir(parents=True, exist_ok=True)
    extra.write_bytes(b"\x01\x02\x03" * 16)

    return Project(
        product_name="Round Trip", manufacturer="Cheng Labs", version="2.1.0",
        upgrade_code="{11111111-2222-3333-4444-555555555555}",
        scope="perMachine",
        files=[FileEntry(str(payload), shortcut=True),
               FileEntry(str(extra), relative="data/maps/level1.bin")],
        ui_mode="install_dir",
        registry=[RegEntry(root="HKLM", key="Software\\Cheng Labs\\Round Trip",
                           name="Version", value="2.1.0", kind="string"),
                  RegEntry(root="HKLM", key="Software\\Cheng Labs\\Round Trip",
                           name="Build", value="7", kind="integer")],
        envvars=[EnvEntry(name="ROUND_HOME", value="[INSTALLFOLDER]")],
        assocs=[AssocEntry(ext="round", exe="Round.exe", description="Round 文档")],
    )


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(("  [PASS] " if ok else "  [FAIL] ") + label + (f" —— {detail}" if detail else ""))
    return ok


def main() -> int:
    project = make_project()
    text = generator.build_wxs_v4(project)
    (OUT / "main.wxs").write_text(text, encoding="utf-8")

    print("== 解析回 Project ==")
    back = generator.parse_wxs(text)
    good = True
    good &= check("产品名", back.product_name == project.product_name, back.product_name)
    good &= check("厂商", back.manufacturer == project.manufacturer, back.manufacturer)
    good &= check("版本", back.version == project.version, back.version)
    good &= check("UpgradeCode", back.upgrade_code == project.upgrade_code)
    good &= check("安装范围", back.scope == project.scope, back.scope)
    good &= check("文件数", len(back.files) == 2, str(len(back.files)))
    rels = sorted(f.relative or f.name for f in back.files)
    good &= check("嵌套路径保留", "data/maps/level1.bin" in rels, str(rels))
    good &= check("快捷方式标记", any(f.shortcut for f in back.files))
    good &= check("注册表条数", len(back.registry) == 2, str(len(back.registry)))
    good &= check("注册表值", any(r.value == "2.1.0" for r in back.registry))
    good &= check("环境变量", len(back.envvars) == 1 and back.envvars[0].name == "ROUND_HOME")
    good &= check("向导识别", back.ui_mode == "install_dir", back.ui_mode)

    print("== 再生成并编译 ==")
    text2 = generator.build_wxs_v4(back)
    (OUT / "again.wxs").write_text(text2, encoding="utf-8")
    msi = builder.build_msi(OUT / "again.wxs", OUT / "roundtrip.msi", log=print,
                            extensions=(builder.UI_EXT,))
    good &= check("MSI 生成", msi.is_file() and msi.stat().st_size > 20000,
                  f"{msi.stat().st_size:,} 字节")

    print("== v3 语法也能解析 ==")
    p3 = make_project()
    p3.ui_mode = "install_dir"
    v3 = generator.build_wxs_v3(p3)
    back3 = generator.parse_wxs(v3)
    good &= check("v3 产品名", back3.product_name == p3.product_name, back3.product_name)
    good &= check("v3 文件数", len(back3.files) == 2, str(len(back3.files)))
    good &= check("v3 嵌套路径", any("data/maps/level1.bin" in (f.relative or "")
                                    for f in back3.files))

    print("结果：" + ("全部通过" if good else "有失败项"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
