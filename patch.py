# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""增量补丁（.msp）生成。

原理：拿「上次发布的 MSI」（baseline）和「这次编出来的 MSI」（update）做差分，
      WiX 用 PatchBaseline 把两者合成一个 .msp，用户双击补丁即可原地升级，
      不用卸旧版、不用重装，体积也远小于完整安装包。

两个硬性前提（本模块已自动处理）：
  1. 两版 MSI 必须同一个 ProductCode —— 这里会先从旧 MSI 读出来，再套到新包上；
  2. WiX 打补丁要在临时目录里反复建 MSI 数据库，如果系统 TEMP 所在的盘
     不给写（本机就踩到过，报 WIX0223 / MSI 2203），必须把 TEMP 换到工作目录。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

import builder
import generator
import msi_import


class PatchError(RuntimeError):
    """补丁生成失败。"""


PATCH_WXS = """<?xml version="1.0" encoding="utf-8"?>
<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs">
  <Patch Id="{patch_code}" Classification="Update" Codepage="936"
         DisplayName="{display}" Manufacturer="{manufacturer}"
         Description="{description}" TargetProductName="{product}"
         AllowRemoval="yes">
    <Media Id="1" Cabinet="patch.cab" EmbedCab="yes">
      <PatchBaseline Id="{baseline_id}" BaselineFile="{baseline}" UpdateFile="{update}" />
    </Media>
    <PatchFamily Id="fam_{family}" Version="{version}"{family_attrs} />
  </Patch>
</Wix>
"""


def _new_guid() -> str:
    return "{" + str(uuid.uuid4()).upper() + "}"


def _escape(text: str) -> str:
    return generator.escape(text or "")


def _family_version(version: str, sequence: int) -> str:
    """PatchFamily/@Version 必须是 x.x.x.x，第 4 段用补丁序号，数值大的排在后面。"""
    parts = [p for p in (version or "1.0.0").split(".") if p.isdigit()][:3]
    while len(parts) < 3:
        parts.append("0")
    return ".".join(parts) + f".{max(0, int(sequence))}"


def build_patch(
    baseline_msi: str | Path,
    update_msi: str | Path,
    out_msp: str | Path,
    *,
    display_name: str,
    version: str,
    manufacturer: str = "",
    description: str = "",
    product_name: str = "",
    sequence: int = 1,
    supersede: bool = True,
    family_id: str = "",
    work_dir: str | Path | None = None,
    log=print,
) -> Path:
    """把两个 MSI 的差量打成 .msp，返回产物路径。

    sequence 是补丁在「补丁链」里的序号：数值大的补丁会取代（supersede）小的，
    有了它多个补丁才能按顺序叠加而不打架——这就是多补丁事务/排序的基础。
    family_id 必须同一个产品线一致（默认由 UpgradeCode 派生），否则补丁之间
    认不出彼此属于同一族，排序就失效。
    """
    baseline = Path(baseline_msi).resolve()
    update = Path(update_msi).resolve()
    msp = Path(out_msp).resolve()
    for path in (baseline, update):
        if not path.is_file():
            raise PatchError(f"找不到 MSI：{path}")

    tool = builder.detect(refresh=True)
    if not tool.ok:
        raise PatchError(tool.detail)
    if tool.kind == "v3":
        raise PatchError("补丁生成需要 WiX v4 及以上（v3 的 pyro 流程未适配）。")
    wix = builder.find_bundled_wix() or shutil.which("wix")
    if not wix:
        raise PatchError("找不到 wix.exe。")

    scratch = Path(work_dir) if work_dir else msp.parent / "_patchwork"
    scratch.mkdir(parents=True, exist_ok=True)

    wxs = scratch / "patch.wxs"
    # 补丁排序靠 PatchFamily/@Version（它会被写进 MsiPatchSequence.Sequence，
    # 必须是 x.x.x.x 四段），第 4 段就是补丁序号；Supersede=yes 表示新补丁取代旧补丁。
    family_attrs = ' Supersede="yes"' if supersede else ""
    family_version = _family_version(version, sequence)
    wxs.write_text(
        PATCH_WXS.format(
            patch_code=_new_guid(),
            display=_escape(display_name or update.stem),
            manufacturer=_escape(manufacturer),
            description=_escape(description or "Incremental update"),
            product=_escape(product_name or display_name or update.stem),
            baseline_id="RTM",
            baseline=str(baseline),
            update=str(update),
            family=family_id or uuid.uuid4().hex[:16].upper(),
            version=family_version,
            family_attrs=family_attrs,
        ),
        encoding="utf-8",
    )

    env = dict(os.environ)
    temp_root = scratch / "temp"
    temp_root.mkdir(parents=True, exist_ok=True)
    env["TEMP"] = env["TMP"] = str(temp_root)      # 换掉系统 TEMP，绕开 WIX0223

    cmd = [
        str(wix), "build", str(wxs), "-o", str(msp),
        "-bt", str(baseline.parent), "-bu", str(update.parent),
    ]
    log("$ " + " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          errors="replace", env=env)
    for line in (proc.stdout + proc.stderr).splitlines():
        if line.strip():
            log(line.rstrip())
    if proc.returncode != 0 or not msp.is_file():
        tail = (proc.stderr or proc.stdout).strip().splitlines()
        raise PatchError("补丁生成失败：" + (tail[-1] if tail else f"返回码 {proc.returncode}"))

    return msp


def build_patch_for_project(
    project: generator.Project,
    baseline_msi: str | Path,
    out_msp: str | Path,
    *,
    sequence: int = 1,
    out_dir: str | Path | None = None,
    log=print,
) -> Path:
    """用当前工程当「新版本」，跟旧 MSI 做差分。

    会自动把旧 MSI 的 ProductCode 复制到新包上（补丁的硬性要求），
    所以这里的编译不会污染界面里的 ProductCode 设置。
    """
    baseline = Path(baseline_msi).resolve()
    props = msi_import.read_properties(baseline)
    old_code = props.get("ProductCode", "")
    if not old_code.startswith("{"):
        old_code = "{" + old_code + "}"
    log(f"[信息] 旧版 ProductCode：{old_code}")

    project.product_code = old_code
    errors = project.validate()
    if errors:
        raise PatchError("；".join(errors))

    work = Path(out_dir) if out_dir else Path(out_msp).resolve().parent / "_patchwork"
    work.mkdir(parents=True, exist_ok=True)
    wxs = work / "update.wxs"
    syntax = builder.wxs_syntax(refresh=True)
    text = (generator.build_wxs_v3(project) if syntax == "v3"
            else generator.build_wxs_v4(project))
    wxs.write_text(text, encoding="utf-8")

    extensions: tuple[str, ...] = ()
    if project.ui_mode != "none" and syntax != "v3":
        extensions = (builder.UI_EXT,)
    update_msi = work / f"{project.product_name or 'update'}-{project.version}.msi"
    builder.build_msi(wxs, update_msi, log=log, extensions=extensions)
    log(f"[OK] 新版本包：{update_msi}")

    return build_patch(
        baseline, update_msi, out_msp,
        display_name=f"{project.product_name} {project.version}",
        version=project.version,
        manufacturer=project.manufacturer,
        description=f"{project.product_name} 增量更新到 {project.version}",
        product_name=project.product_name,
        sequence=sequence,
        family_id=uuid.uuid5(uuid.NAMESPACE_OID, project.upgrade_code.upper()).hex[:16].upper(),
        work_dir=work,
        log=log,
    )
