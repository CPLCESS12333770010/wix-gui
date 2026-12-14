# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""高级选项自检：安装向导 + 注册表 + 环境变量 + 文件关联 + .exe 引导包。

运行：python tools\\adv_selftest.py
产物落在 output\\adv\\，退出码 0 = 全部通过。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import builder                                   # noqa: E402
import generator                                 # noqa: E402
from generator import AssocEntry, EnvEntry, FileEntry, Project, RegEntry  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "output" / "adv"

RTF = (r"{\rtf1\ansi\deff0{\fonttbl{\f0 Microsoft YaHei;}}\fs20 "
       r"GNU GENERAL PUBLIC LICENSE Version 2\par "
       r"This program is free software; you can redistribute it.\par}")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    payload = OUT / "payload" / "AdvDemo.exe"
    payload.parent.mkdir(parents=True, exist_ok=True)
    payload.write_bytes(b"MZ" + b"\x00" * 1024)

    rtf = OUT / "license.rtf"
    rtf.write_text(RTF, encoding="ascii")

    project = Project(
        product_name="Adv Demo", manufacturer="Cheng Labs", version="1.2.3",
        scope="perMachine",
        files=[FileEntry(str(payload), shortcut=True),
               FileEntry(str(rtf), relative="docs/license.rtf")],
        ui_mode="install_dir",
        license_rtf=str(rtf),
        registry=[RegEntry(root="HKLM", key="Software\\Cheng Labs\\Adv Demo",
                           name="Version", value="1.2.3", kind="string")],
        envvars=[EnvEntry(name="ADV_DEMO_HOME", value="[INSTALLFOLDER]",
                          system=True, append=False)],
        assocs=[AssocEntry(ext="advdemo", exe="AdvDemo.exe", description="Adv Demo 文档")],
        bundle=True,
    )
    errors = project.validate()
    if errors:
        print("校验失败：" + "; ".join(errors))
        return 1

    text = generator.build_wxs_v4(project)
    wxs = OUT / "main.wxs"
    wxs.write_text(text, encoding="utf-8")
    for token in ('ui:WixUI', 'WIXUI_INSTALLDIR', 'WixUILicenseRtf',
                  'RegistryComponents', 'EnvComponents', 'AssocComponents',
                  'Software\\Classes\\.advdemo'):
        if token not in text:
            print(f"生成结果缺少：{token}")
            return 1
    print("[OK] wxs 含向导 / 注册表 / 环境变量 / 文件关联")

    msi = builder.build_msi(wxs, OUT / "AdvDemo.msi", log=print,
                            extensions=(builder.UI_EXT,))
    print(f"[OK] MSI {msi.stat().st_size:,} 字节")

    bwxs = OUT / "bundle.wxs"
    bwxs.write_text(generator.build_bundle_wxs(project, msi.name), encoding="utf-8")
    exe = builder.build_bundle(bwxs, OUT / "AdvDemo-setup.exe", log=print)
    print(f"[OK] 引导包 {exe.stat().st_size:,} 字节")
    print("结果：通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
