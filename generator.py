# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""WiX 源文件（.wxs）生成器。

支持两种输出：WiX v3（2006/wi 命名空间，candle+light）与 WiX v4/v5
（http://wixtoolset.org/schemas/v4/wxs，wix.exe build）。
"""

from __future__ import annotations

import os
import posixpath
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from xml.sax.saxutils import escape as _xml_escape


def escape(text: str) -> str:
    """XML 属性值转义：除了 & < > 还要把 " 转掉，否则含引号的值写出来不是合法 XML。"""
    return _xml_escape(str(text), {'"': "&quot;"})


@dataclass
class FileEntry:
    """一个待打包的文件。"""

    source: str                 # 源文件绝对路径
    shortcut: bool = False      # 是否给它建桌面/开始菜单快捷方式
    relative: str = ""          # 安装目标内的相对路径（含子目录），空表示装到根

    @property
    def name(self) -> str:
        return os.path.basename(self.source)

    @property
    def rel_dir(self) -> str:
        """目标目录（相对安装根），统一用 / 分隔，根目录返回空串。"""
        return posixpath.dirname(self.relative.replace("\\", "/").strip("/"))

    @property
    def stem(self) -> str:
        return os.path.splitext(self.name)[0]

    @property
    def is_exe(self) -> bool:
        return self.name.lower().endswith(".exe")


@dataclass
class RegEntry:
    """一条注册表键值。"""

    root: str = "HKLM"          # HKLM / HKCU / HKCR
    key: str = ""               # 例如 Software\\MyCompany\\MyApp
    name: str = ""              # 值名，空表示默认值
    value: str = ""
    kind: str = "string"        # string / integer / expandable

    def describe(self) -> str:
        return f"{self.root}\\{self.key}\\{self.name or '(默认)'} = {self.value}"


@dataclass
class EnvEntry:
    """一条环境变量。"""

    name: str = ""
    value: str = ""
    system: bool = True         # True=系统变量, False=当前用户变量
    append: bool = False        # True=追加到末尾（Part=last），常用于 PATH

    def describe(self) -> str:
        scope = "系统" if self.system else "用户"
        act = "追加" if self.append else "设置"
        return f"[{scope}]{act} {self.name} = {self.value}"


@dataclass
class AssocEntry:
    """文件关联：把某个扩展名绑到一个 exe 上。"""

    ext: str = ""               # 不带点，例如 myext
    prog_id: str = ""           # 空则由厂商+产品+扩展名派生
    description: str = ""
    exe: str = ""               # 目标 exe 的安装相对路径或文件名

    def describe(self) -> str:
        return f".{self.ext.lstrip('.')} → {self.exe}"


@dataclass
class Project:
    """安装包工程描述。"""

    product_name: str = "MyApp"
    manufacturer: str = "MyCompany"
    version: str = "1.0.0"
    upgrade_code: str = ""          # 大写的 GUID
    product_code: str = ""          # 留空=每次编译自动生成（做 .msp 补丁时要固定成同一个）
    install_dir_name: str = ""      # 默认与产品名同名
    scope: str = "perMachine"       # perMachine / perUser
    files: list[FileEntry] = field(default_factory=list)

    # ---- 高级选项 ----
    ui_mode: str = "none"           # none / install_dir / feature_tree（带安装向导）
    license_rtf: str = ""           # 许可协议 RTF，用于向导里的协议页
    registry: list[RegEntry] = field(default_factory=list)
    envvars: list[EnvEntry] = field(default_factory=list)
    assocs: list[AssocEntry] = field(default_factory=list)
    bundle: bool = False            # 额外产出 .exe 引导安装包（Burn）
    upgrade_policy: str = "block"   # block: 装低版本报错 / same: 允许同版本重装
                                    # downgrade: 允许降级覆盖
    welcome_title: str = ""         # 欢迎页大标题，空 = 用默认「欢迎使用 [ProductName] 安装向导」
    dialog_bmp: str = ""            # 欢迎/维护页左侧图（493×312）
    banner_bmp: str = ""            # 各页顶部横幅（493×58）

    def __post_init__(self) -> None:
        if not self.install_dir_name:
            self.install_dir_name = self.product_name
        if not self.upgrade_code:
            self.upgrade_code = "{" + str(uuid.uuid4()).upper() + "}"

    @property
    def reg_root(self) -> str:
        """全机安装写 HKLM，免管理员的用户级安装写 HKCU。"""
        return "HKLM" if self.scope == "perMachine" else "HKCU"

    # ---------- 校验 ----------
    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.product_name.strip():
            errors.append("产品名称不能为空。")
        if not self.manufacturer.strip():
            errors.append("厂商名称不能为空。")
        if not _version_ok(self.version):
            errors.append("版本号必须是 1 到 4 段数字，例如 1.0.0 或 1.2.3.4。")
        if not _guid_ok(self.upgrade_code):
            errors.append("UpgradeCode 必须是 {8-4-4-4-12} 格式的 GUID。")
        if self.product_code and not _guid_ok(self.product_code):
            errors.append("ProductCode 必须是 {8-4-4-4-12} 格式的 GUID，或留空。")
        if not self.files:
            errors.append("至少要添加一个文件。")
        seen: dict[str, str] = {}
        for f in self.files:
            if not os.path.isfile(f.source):
                errors.append(f"文件不存在：{f.source}")
            rel = f.relative.replace("\\", "/").strip("/")
            if ".." in rel.split("/"):
                errors.append(f"目标路径不能包含 ..：{f.relative}")
            deployed = (rel or f.name).lower()      # 没写 relative 就按文件名落到根目录
            if deployed in seen:
                errors.append(f"安装路径重复（{rel or f.name}）：{seen[deployed]} 与 {f.source}")
            else:
                seen[deployed] = f.source
        if self.ui_mode not in ("none", "install_dir", "feature_tree"):
            errors.append(f"未知的安装界面类型：{self.ui_mode}")
        if self.upgrade_policy not in ("block", "same", "downgrade"):
            errors.append(f"未知的版本迁移策略：{self.upgrade_policy}")
        if self.license_rtf and not os.path.isfile(self.license_rtf):
            errors.append(f"许可协议 RTF 不存在：{self.license_rtf}")
        for label, path in (("左侧图", self.dialog_bmp), ("顶部横幅", self.banner_bmp)):
            if path and not os.path.isfile(path):
                errors.append(f"{label}不存在：{path}")
        names = {e.relative.replace("\\", "/").strip("/") or e.name for e in self.files}
        for item in self.registry:
            if not item.key.strip():
                errors.append("注册表项缺少键路径。")
            if item.kind not in ("string", "integer", "expandable"):
                errors.append(f"注册表值的类型不支持：{item.kind}")
        for item in self.envvars:
            if not item.name.strip():
                errors.append("环境变量缺少名称。")
        for item in self.assocs:
            if not item.ext.strip("."):
                errors.append("文件关联缺少扩展名。")
            if item.exe and item.exe.replace("\\", "/").strip("/") not in names:
                errors.append(f"文件关联指向的 exe 不在安装清单里：{item.exe}")
        return errors


def _version_ok(text: str) -> bool:
    parts = text.strip().split(".")
    if not 1 <= len(parts) <= 4:
        return False
    return all(p.isdigit() and 0 <= int(p) <= 65535 for p in parts)


def _guid_ok(text: str) -> bool:
    body = text.strip().strip("{}")
    if len(body) != 36:
        return False
    try:
        uuid.UUID(body)
    except ValueError:
        return False
    return True


# ---------------------------------------------------------------- 组件表
def _slug(name: str) -> str:
    keep = [c if (c.isalnum()) else "_" for c in name]
    slug = "".join(keep).strip("_")
    return (slug or "item")[:32]


def _dir_plan(project: Project) -> tuple[list[str], dict[str, str]]:
    """收集所有目标子目录，返回 (按深度排序的目录列表, 目录→Directory Id)。"""
    found: set[str] = set()
    for entry in project.files:
        parent = entry.rel_dir
        while parent:
            found.add(parent)
            parent = posixpath.dirname(parent)
    ordered = sorted(found, key=lambda p: (p.count("/"), p))
    mapping: dict[str, str] = {}
    for index, rel in enumerate(ordered, start=1):
        mapping[rel] = f"DIR_{index:03d}_{_slug(rel.replace('/', '_'))}"
    return ordered, mapping


def _dir_id(entry: FileEntry, mapping: dict[str, str]) -> str:
    return mapping.get(entry.rel_dir, "INSTALLFOLDER")


def _components(project: Project) -> list[tuple[str, str, FileEntry]]:
    """返回 [(component_id, file_id, entry)]，GUID 稳定可复现。"""
    result = []
    for index, entry in enumerate(project.files, start=1):
        comp_id = f"cmp_{index:03d}_{_slug(entry.name)}"
        file_id = f"fil_{index:03d}_{_slug(entry.name)}"
        result.append((comp_id, file_id, entry))
    return result


def _file_guid(project: Project, index: int) -> str:
    """按 UpgradeCode + 序号派生稳定 GUID，重编译不会变。"""
    seed = uuid.UUID(project.upgrade_code.strip("{}"))
    return "{" + str(uuid.uuid5(seed, f"file-{index}")).upper() + "}"


def _shortcut_names(project: Project, shortcut_files: list) -> list[str]:
    """快捷方式显示名：用文件基名，重名时补序号，避免互相覆盖。"""
    names: list[str] = []
    used: dict[str, int] = {}
    for _, _, entry in shortcut_files:
        base = entry.stem or entry.name
        count = used.get(base, 0) + 1
        used[base] = count
        names.append(base if count == 1 else f"{base} ({count})")
    return names


def _dir_block_lines(ordered: list[str], mapping: dict[str, str],
                     indent: int, lines: list[str]) -> None:
    """把目录树按嵌套层级输出为 <Directory> 元素（ordered 已按深度排序）。"""
    stack: list[str] = []

    def pad(depth: int) -> str:
        return " " * (indent + 2 * depth)

    for rel in ordered:
        parent = posixpath.dirname(rel)
        while stack and stack[-1] != parent:
            stack.pop()
            lines.append(f'{pad(len(stack))}</Directory>')
        lines.append(f'{pad(len(stack))}<Directory Id="{mapping[rel]}" '
                     f'Name="{escape(posixpath.basename(rel))}">')
        stack.append(rel)
    while stack:
        stack.pop()
        lines.append(f'{pad(len(stack))}</Directory>')


# ---------------------------------------------------------------- v4 / v5
def _file_lookup(comps) -> dict[str, str]:
    """安装相对路径 / 文件名 → File Id，供文件关联的 TargetFile 使用。"""
    mapping: dict[str, str] = {}
    for _comp_id, file_id, entry in comps:
        rel = entry.relative.replace("\\", "/").strip("/") or entry.name
        mapping[rel] = file_id
        mapping.setdefault(rel.lower(), file_id)
        mapping.setdefault(entry.name.lower(), file_id)
    return mapping


def _extra_component_groups(project: Project, comps) -> tuple[list[str], list[str]]:
    """生成注册表 / 环境变量 / 文件关联三组组件。

    返回 (XML 行, 需要被 Feature 引用的 ComponentGroup Id 列表)。
    """
    lines: list[str] = []
    refs: list[str] = []
    seed = uuid.UUID(project.upgrade_code.strip("{}"))
    keypath_key = (f"Software\\{project.manufacturer}\\{project.product_name}"
                   f"\\Components")

    def guid(tag: str, index: int) -> str:
        return "{" + str(uuid.uuid5(seed, f"{tag}-{index}")).upper() + "}"

    if project.registry:
        refs.append("RegistryComponents")
        lines.append('    <ComponentGroup Id="RegistryComponents">')
        for index, item in enumerate(project.registry, start=1):
            root = item.root if item.root else project.reg_root
            lines.append(f'      <Component Id="cmp_reg_{index:03d}" '
                         f'Guid="{guid("reg", index)}" Directory="INSTALLFOLDER">')
            lines.append(f'        <RegistryKey Root="{root}" '
                         f'Key="{escape(item.key.strip(chr(92)))}">')
            name_attr = f' Name="{escape(item.name)}"' if item.name.strip() else ''
            lines.append(f'          <RegistryValue{name_attr} Type="{item.kind}" '
                         f'Value="{escape(item.value)}" KeyPath="yes" />')
            lines.append('        </RegistryKey>')
            lines.append('      </Component>')
        lines.append('    </ComponentGroup>')

    if project.envvars:
        refs.append("EnvComponents")
        lines.append('    <ComponentGroup Id="EnvComponents">')
        for index, item in enumerate(project.envvars, start=1):
            system = "yes" if item.system else "no"
            part = "last" if item.append else "all"
            lines.append(f'      <Component Id="cmp_env_{index:03d}" '
                         f'Guid="{guid("env", index)}" Directory="INSTALLFOLDER">')
            lines.append(f'        <Environment Id="env_{index:03d}" '
                         f'Name="{escape(item.name)}" Value="{escape(item.value)}" '
                         f'System="{system}" Action="set" Part="{part}" Permanent="no" />')
            lines.append(f'        <RegistryValue Root="{project.reg_root}" '
                         f'Key="{escape(keypath_key)}" Name="env{index:03d}" '
                         f'Type="integer" Value="1" KeyPath="yes" />')
            lines.append('      </Component>')
        lines.append('    </ComponentGroup>')

    if project.assocs:
        refs.append("AssocComponents")
        lines.append('    <ComponentGroup Id="AssocComponents">')
        for index, item in enumerate(project.assocs, start=1):
            ext = item.ext.strip().lstrip(".")
            prog = (item.prog_id.strip()
                    or f"{_slug(project.manufacturer)}.{_slug(project.product_name)}.{_slug(ext)}")
            label = item.description or project.product_name
            target = item.exe.replace("\\", "/").strip("/")
            if target:
                command = f'[INSTALLFOLDER]{escape(target)}'
            else:
                exes = [c for c in comps if c[2].is_exe]
                command = f'[INSTALLFOLDER]{escape(exes[0][2].name)}' if exes else ""
            lines.append(f'      <Component Id="cmp_assoc_{index:03d}" '
                         f'Guid="{guid("assoc", index)}" Directory="INSTALLFOLDER">')
            lines.append(f'        <RegistryKey Root="{project.reg_root}" '
                         f'Key="Software\\Classes\\.{escape(ext)}">')
            lines.append(f'          <RegistryValue Type="string" Value="{escape(prog)}" '
                         f'KeyPath="yes" />')
            lines.append('        </RegistryKey>')
            lines.append(f'        <RegistryKey Root="{project.reg_root}" '
                         f'Key="Software\\Classes\\{escape(prog)}">')
            lines.append(f'          <RegistryValue Type="string" Value="{escape(label)}" />')
            lines.append('          <RegistryKey Key="shell\\open\\command">')
            lines.append(f'            <RegistryValue Type="string" '
                         f'Value="&quot;{escape(command)}&quot; &quot;%1&quot;" />')
            lines.append('          </RegistryKey>')
            lines.append('        </RegistryKey>')
            lines.append('      </Component>')
        lines.append('    </ComponentGroup>')

    return lines, refs


def ui_id(project: Project) -> str:
    """ui_mode → WixUI 界面集名字。

    install_dir  = 欢迎/许可/选目录 → 装完即止；第二次运行只能修复或删除（WixUI 会置 ARPNOMODIFY）。
    feature_tree = 欢迎/许可/自定义（位置 + 功能树）→ 第二次运行可选「更改/修复/删除」，
                   跟 LibreOffice 那种维护界面一致。
    """
    return "WixUI_FeatureTree" if project.ui_mode == "feature_tree" else "WixUI_InstallDir"


def build_wxl(project: Project) -> str | None:
    """生成界面文案的本地化文件；没有自定义标题时返回 None。

    覆盖的 Id 是 WixUI 扩展里真实存在的：
    WelcomeDlgTitle / MaintenanceWelcomeDlgTitle / ExitDialogTitle。
    标题后面的 [ProductName] 仍然可用，写不写都行。
    """
    title = (project.welcome_title or "").strip()
    if not title:
        return None
    heading = "{\\WixUI_Font_Bigger}" + escape(title)
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<WixLocalization Culture="zh-CN" Codepage="936" '
        'xmlns="http://wixtoolset.org/schemas/v4/wxl">',
        f'  <String Id="WelcomeDlgTitle" Value="{heading}" />',
        f'  <String Id="MaintenanceWelcomeDlgTitle" Value="{heading}" />',
        f'  <String Id="ExitDialogTitle" Value="{heading}" />',
        '</WixLocalization>',
    ]
    return "\n".join(lines) + "\n"


def upgrade_line(project: Project) -> str:
    """MajorUpgrade 元素，按版本迁移策略加属性。"""
    parts = ['<MajorUpgrade DowngradeErrorMessage="已安装更新版本，请先卸载。"']
    if project.upgrade_policy == "same":
        parts.append('AllowSameVersionUpgrades="yes"')
    elif project.upgrade_policy == "downgrade":
        parts.append('AllowDowngrades="yes"')
    return " ".join(parts) + " />"


def build_wxs_v4(project: Project) -> str:
    comps = _components(project)
    ordered_dirs, dir_map = _dir_plan(project)
    extra_lines, extra_refs = _extra_component_groups(project, comps)
    lines: list[str] = []
    add = lines.append

    add('<?xml version="1.0" encoding="utf-8"?>')
    add('<!-- 由 WiX GUI 生成，WiX v4/v5 语法 -->')
    ns = 'xmlns="http://wixtoolset.org/schemas/v4/wxs"'
    if project.ui_mode != "none":
        ns += ' xmlns:ui="http://wixtoolset.org/schemas/v4/wxs/ui"'
    add(f'<Wix {ns}>')
    pc = f'ProductCode="{project.product_code}" ' if project.product_code else ""
    add(
        f'  <Package Name="{escape(project.product_name)}" '
        f'Manufacturer="{escape(project.manufacturer)}" '
        f'Version="{escape(project.version)}" '
        f'UpgradeCode="{project.upgrade_code}" '
        f'{pc}'
        f'Language="2052" Codepage="936" Compressed="yes" Scope="{project.scope}">'
    )
    add('    ' + upgrade_line(project))
    add('    <MediaTemplate EmbedCab="yes" />')
    if project.ui_mode != "none":
        if project.license_rtf:
            add(f'    <WixVariable Id="WixUILicenseRtf" '
                f'Value="{escape(project.license_rtf)}" />')
        add(f'    <ui:WixUI Id="{ui_id(project)}" />')
        if project.ui_mode == "install_dir":
            add('    <Property Id="WIXUI_INSTALLDIR" Value="INSTALLFOLDER" />')
        if project.banner_bmp:
            add(f'    <WixVariable Id="WixUIBannerBmp" '
                f'Value="{escape(project.banner_bmp)}" />')
        if project.dialog_bmp:
            add(f'    <WixVariable Id="WixUIDialogBmp" '
                f'Value="{escape(project.dialog_bmp)}" />')

    root = "ProgramFiles6432Folder" if project.scope == "perMachine" else "LocalAppDataFolder"
    add(f'    <StandardDirectory Id="{root}">')
    add(f'      <Directory Id="INSTALLFOLDER" Name="{escape(project.install_dir_name)}"'
        + ('>' if ordered_dirs else ' />'))
    if ordered_dirs:
        _dir_block_lines(ordered_dirs, dir_map, 8, lines)
        add('      </Directory>')
    add('    </StandardDirectory>')
    add('    <StandardDirectory Id="ProgramMenuFolder">')
    add(f'      <Directory Id="AppMenuFolder" Name="{escape(project.product_name)}" />')
    add('    </StandardDirectory>')
    add('    <StandardDirectory Id="DesktopFolder" />')
    add(f'    <Feature Id="MainFeature" Title="{escape(project.product_name)}" Level="1">')
    add('      <ComponentGroupRef Id="MainComponents" />')
    if any(e.shortcut for e in project.files):
        add('      <ComponentGroupRef Id="ShortcutComponents" />')
    for ref in extra_refs:
        add(f'      <ComponentGroupRef Id="{ref}" />')
    add('    </Feature>')
    add('  </Package>')

    # 主组件
    add('  <Fragment Id="MainFragment">')
    add('    <ComponentGroup Id="MainComponents">')
    for index, (comp_id, file_id, entry) in enumerate(comps, start=1):
        guid = _file_guid(project, index)
        target_dir = _dir_id(entry, dir_map)
        add(f'      <Component Id="{comp_id}" Guid="{guid}" Directory="{target_dir}">')
        add(f'        <File Id="{file_id}" Source="{escape(entry.source)}"'
            f' Name="{escape(entry.name)}" KeyPath="yes" />')
        add('      </Component>')
    add('    </ComponentGroup>')
    add('  </Fragment>')

    # 快捷方式组件
    shortcut_files = [c for c in comps if c[2].shortcut]
    if shortcut_files:
        seed = uuid.UUID(project.upgrade_code.strip("{}"))
        display_names = _shortcut_names(project, shortcut_files)
        add('  <Fragment Id="ShortcutFragment">')
        add('    <ComponentGroup Id="ShortcutComponents" Directory="AppMenuFolder">')
        for index, ((comp_id, file_id, entry), shown) in enumerate(
                zip(shortcut_files, display_names), start=1):
            target_dir = _dir_id(entry, dir_map)
            target = f"[{target_dir}]{escape(entry.name)}"
            guid_menu = "{" + str(uuid.uuid5(seed, f"shortcut-{index}")).upper() + "}"
            add(f'      <Component Id="cmp_shortcut_{index:03d}" Guid="{guid_menu}">')
            add(f'        <Shortcut Id="lnk_start_{index}" '
                f'Name="{escape(shown)}" '
                f'Target="{target}" '
                f'WorkingDirectory="{target_dir}" />')
            add(f'        <RemoveFolder Id="rm_start_{index:03d}" Directory="AppMenuFolder" '
                f'On="uninstall" />')
            add(f'        <RegistryValue Root="{project.reg_root}" Key="Software\\'
                f'{escape(project.manufacturer)}\\{escape(project.product_name)}" '
                f'Name="startmenu{index}" Type="integer" Value="1" KeyPath="yes" />')
            add('      </Component>')
            guid_desk = "{" + str(uuid.uuid5(seed, f"desktop-{index}")).upper() + "}"
            add(f'      <Component Id="cmp_desktop_{index:03d}" Directory="DesktopFolder" '
                f'Guid="{guid_desk}">')
            add(f'        <Shortcut Id="lnk_desktop_{index}" '
                f'Name="{escape(shown)}" '
                f'Target="{target}" '
                f'WorkingDirectory="{target_dir}" />')
            add(f'        <RegistryValue Root="{project.reg_root}" Key="Software\\'
                f'{escape(project.manufacturer)}\\{escape(project.product_name)}" '
                f'Name="desktop{index}" Type="integer" Value="1" KeyPath="yes" />')
            add('      </Component>')
        add('    </ComponentGroup>')
        add('  </Fragment>')

    if extra_lines:
        add('  <Fragment Id="ExtraFragment">')
        lines.extend(extra_lines)
        add('  </Fragment>')

    add('</Wix>')
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- v3
def build_wxs_v3(project: Project) -> str:
    comps = _components(project)
    ordered_dirs, dir_map = _dir_plan(project)
    extra_lines, extra_refs = _extra_component_groups(project, comps)
    lines: list[str] = []
    add = lines.append

    add('<?xml version="1.0" encoding="utf-8"?>')
    add('<!-- 由 WiX GUI 生成，WiX v3 语法（candle + light） -->')
    add('<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">')
    pid = project.product_code or "*"
    add(
        f'  <Product Id="{pid}" Name="{escape(project.product_name)}" '
        f'Language="2052" Codepage="936" Version="{escape(project.version)}" '
        f'Manufacturer="{escape(project.manufacturer)}" '
        f'UpgradeCode="{project.upgrade_code}">'
    )
    add(f'    <Package InstallerVersion="500" Compressed="yes" InstallScope="{project.scope}" />')
    add('    ' + upgrade_line(project))
    add('    <MediaTemplate EmbedCab="yes" />')
    if project.ui_mode != "none":
        if project.license_rtf:
            add(f'    <WixVariable Id="WixUILicenseRtf" '
                f'Value="{escape(project.license_rtf)}" />')
        add(f'    <UIRef Id="{ui_id(project)}" />')
        if project.ui_mode == "install_dir":
            add('    <Property Id="WIXUI_INSTALLDIR" Value="INSTALLFOLDER" />')
        if project.banner_bmp:
            add(f'    <WixVariable Id="WixUIBannerBmp" '
                f'Value="{escape(project.banner_bmp)}" />')
        if project.dialog_bmp:
            add(f'    <WixVariable Id="WixUIDialogBmp" '
                f'Value="{escape(project.dialog_bmp)}" />')

    root = "ProgramFiles64Folder" if project.scope == "perMachine" else "LocalAppDataFolder"
    add('    <Directory Id="TARGETDIR" Name="SourceDir">')
    add(f'      <Directory Id="{root}">')
    add(f'        <Directory Id="INSTALLFOLDER" Name="{escape(project.install_dir_name)}"'
        + ('>' if ordered_dirs else ' />'))
    if ordered_dirs:
        _dir_block_lines(ordered_dirs, dir_map, 10, lines)
        add('        </Directory>')
    add('      </Directory>')
    add('      <Directory Id="ProgramMenuFolder">')
    add(f'        <Directory Id="AppMenuFolder" Name="{escape(project.product_name)}" />')
    add('      </Directory>')
    add('      <Directory Id="DesktopFolder" />')
    add('    </Directory>')
    add(f'    <Feature Id="MainFeature" Title="{escape(project.product_name)}" Level="1">')
    add('      <ComponentGroupRef Id="MainComponents" />')
    if any(e.shortcut for e in project.files):
        add('      <ComponentGroupRef Id="ShortcutComponents" />')
    for ref in extra_refs:
        add(f'      <ComponentGroupRef Id="{ref}" />')
    add('    </Feature>')
    add('  </Product>')

    add('  <Fragment>')
    add('    <ComponentGroup Id="MainComponents">')
    for index, (comp_id, file_id, entry) in enumerate(comps, start=1):
        add(f'      <Component Id="{comp_id}" Guid="{_file_guid(project, index)}" '
            f'Directory="{_dir_id(entry, dir_map)}">')
        add(f'        <File Id="{file_id}" Source="{escape(entry.source)}" '
            f'Name="{escape(entry.name)}" KeyPath="yes" />')
        add('      </Component>')
    add('    </ComponentGroup>')
    add('  </Fragment>')

    shortcut_files = [c for c in comps if c[2].shortcut]
    if shortcut_files:
        seed = uuid.UUID(project.upgrade_code.strip("{}"))
        display_names = _shortcut_names(project, shortcut_files)
        add('  <Fragment>')
        add('    <ComponentGroup Id="ShortcutComponents" Directory="AppMenuFolder">')
        for index, ((comp_id, file_id, entry), shown) in enumerate(
                zip(shortcut_files, display_names), start=1):
            target_dir = _dir_id(entry, dir_map)
            target = f"[{target_dir}]{escape(entry.name)}"
            add(f'      <Component Id="cmp_shortcut_{index:03d}" '
                f'Guid="{"{" + str(uuid.uuid5(seed, f"shortcut-{index}")).upper() + "}"}">')
            add(f'        <Shortcut Id="lnk_start_{index}" Name="{escape(shown)}" '
                f'Target="{target}" WorkingDirectory="{target_dir}" />')
            add(f'        <RemoveFolder Id="rm_start_{index:03d}" Directory="AppMenuFolder" '
                f'On="uninstall" />')
            add(f'        <RegistryValue Root="{project.reg_root}" Key="Software\\'
                f'{escape(project.manufacturer)}\\{escape(project.product_name)}" '
                f'Name="startmenu{index}" Type="integer" Value="1" KeyPath="yes" />')
            add('      </Component>')
            add(f'      <Component Id="cmp_desktop_{index:03d}" Directory="DesktopFolder" '
                f'Guid="{"{" + str(uuid.uuid5(seed, f"desktop-{index}")).upper() + "}"}">')
            add(f'        <Shortcut Id="lnk_desktop_{index}" Name="{escape(shown)}" '
                f'Target="{target}" WorkingDirectory="{target_dir}" />')
            add(f'        <RegistryValue Root="{project.reg_root}" Key="Software\\'
                f'{escape(project.manufacturer)}\\{escape(project.product_name)}" '
                f'Name="desktop{index}" Type="integer" Value="1" KeyPath="yes" />')
            add('      </Component>')
        add('    </ComponentGroup>')
        add('  </Fragment>')

    if extra_lines:
        add('  <Fragment>')
        lines.extend(extra_lines)
        add('  </Fragment>')

    add('</Wix>')
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- Burn 引导包
def build_bundle_wxs(project: Project, msi_file_name: str) -> str:
    """生成 Burn 引导包：把一个 .msi 包成双击即安装的 .exe。"""
    seed = uuid.UUID(project.upgrade_code.strip("{}"))
    bundle_upgrade = "{" + str(uuid.uuid5(seed, "bundle")).upper() + "}"
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<!-- 由 WiX GUI 生成的引导安装包（Burn） -->',
        '<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs"',
        '     xmlns:bal="http://wixtoolset.org/schemas/v4/wxs/bal">',
        f'  <Bundle Name="{escape(project.product_name)}" '
        f'Version="{escape(project.version)}" '
        f'Manufacturer="{escape(project.manufacturer)}" '
        f'UpgradeCode="{bundle_upgrade}">',
        '    <BootstrapperApplication>',
        f'      <bal:WixStandardBootstrapperApplication Theme="hyperlinkLicense" '
        f'LicenseUrl="https://www.gnu.org/licenses/old-licenses/gpl-2.0.html" />',
        '    </BootstrapperApplication>',
        '    <Chain>',
        f'      <MsiPackage SourceFile="{escape(msi_file_name)}" Vital="yes" '
        f'Compressed="yes" />',
        '    </Chain>',
        '  </Bundle>',
        '</Wix>',
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- 反向读 .wxs
_KIND_BY_TYPE = {"string": "string", "integer": "integer",
                 "expandable": "expandable", "binary": "string"}


def _split_tag(tag: str) -> tuple[str, str]:
    """'{ns}Name' → (ns, 'Name')；无命名空间返回 ('', tag)。"""
    if tag.startswith("{"):
        ns, _, name = tag[1:].partition("}")
        return ns, name
    return "", tag


def _children(elem, ns: str, name: str):
    return elem.findall(f"{{{ns}}}{name}" if ns else name)


_STANDARD_DIRS = {
    "TARGETDIR", "ProgramFilesFolder", "ProgramFiles64Folder",
    "ProgramFiles6432Folder", "ProgramFiles", "LocalAppDataFolder",
    "AppDataFolder", "CommonAppDataFolder", "DesktopFolder",
    "ProgramMenuFolder", "StartMenuFolder", "WindowsFolder",
}


def parse_wxs(text: str) -> Project:
    """把一份 .wxs 尽量还原成 Project（可视化编辑用）。

    只认本工具生成过的结构与常见手写写法：产品信息 / 目录树 + 文件 / 快捷方式 /
    RegistryKey 注册表树 / Environment。ProgId、CustomAction 之类保持原样不进模型。
    """
    root = ET.fromstring(text)
    ns, _ = _split_tag(root.tag)
    pkg = None
    for tag in ("Package", "Product"):
        found = _children(root, ns, tag)
        if found:
            pkg = found[0]
            break
    if pkg is None:
        raise ValueError("这不是一个 WiX 源文件：找不到 Package / Product 节点。")

    def attr(elem, name: str, default: str = "") -> str:
        return elem.get(name, default) or default

    scope = attr(pkg, "Scope") or "perMachine"
    install_scope = _children(pkg, ns, "Package")
    if install_scope:
        scope = attr(install_scope[0], "InstallScope", scope)

    project = Project(
        product_name=attr(pkg, "Name", "MyApp"),
        manufacturer=attr(pkg, "Manufacturer", "MyCompany"),
        version=attr(pkg, "Version", "1.0.0"),
        upgrade_code=attr(pkg, "UpgradeCode") or attr(pkg, "Id"),
        scope=scope if scope in ("perMachine", "perUser") else "perMachine",
    )
    if not _guid_ok(project.upgrade_code):
        project.upgrade_code = "{" + str(uuid.uuid4()).upper() + "}"

    # ---- 目录树：算出每个 Directory Id 相对安装根的位置
    rel_of: dict[str, str] = {}
    install_root_ids = {"INSTALLFOLDER", "INSTALLLOCATION"}

    def walk(elem, stack: list[str], inside_root: bool,
             parent_standard: bool = False) -> None:
        for child in list(elem):
            _, tag = _split_tag(child.tag)
            if tag == "StandardDirectory":
                walk(child, stack, inside_root, True)
                continue
            if tag != "Directory":
                walk(child, stack, inside_root, parent_standard)
                continue
            dir_id = attr(child, "Id")
            name = attr(child, "Name")
            is_std = dir_id in _STANDARD_DIRS or dir_id.endswith("Folder")
            becomes_root = (dir_id in install_root_ids
                            or (not inside_root and not is_std
                                and parent_standard and bool(name)))
            now_inside = inside_root or becomes_root
            if now_inside and name and not becomes_root:
                stack = stack + [name]
            if dir_id:
                rel_of[dir_id] = "/".join(stack)
            walk(child, stack, now_inside, is_std)

    walk(root, [], False)

    # ---- 组件里的文件 + 快捷方式
    targets: set[str] = set()
    for shortcut in root.iter(f"{{{ns}}}Shortcut" if ns else "Shortcut"):
        target = (shortcut.get("Target") or "").replace("\\", "/")
        if target.startswith("[") and "]" in target:
            dir_id, _, rest = target[1:].partition("]")
            targets.add(posixpath.join(rel_of.get(dir_id, ""), rest.strip("/")))
        elif target:
            targets.add(target.lstrip("/"))

    entries: list[FileEntry] = []
    for component in root.iter(f"{{{ns}}}Component" if ns else "Component"):
        dir_id = attr(component, "Directory")
        for file_elem in list(component):
            _, tag = _split_tag(file_elem.tag)
            if tag != "File":
                continue
            source = attr(file_elem, "Source")
            name = attr(file_elem, "Name") or (os.path.basename(source) if source else "")
            if not source:
                continue
            rel = rel_of.get(dir_id, "")
            relative = posixpath.join(rel, name) if rel else ""
            wants_shortcut = name.lower().endswith(".exe") and (
                relative in targets or name in targets)
            entries.append(FileEntry(source, shortcut=wants_shortcut, relative=relative))
    project.files = entries

    # ---- 注册表：只认 RegistryKey 树（键路径写法的那些）
    #      Software\Classes 下的是文件关联，导入时忽略（改完再生成会自动重写）
    registry: list[RegEntry] = []
    for component in root.iter(f"{{{ns}}}Component" if ns else "Component"):
        for child in list(component):
            if _split_tag(child.tag)[1] != "RegistryKey":
                continue
            key_path = (child.get("Key") or "").lower()
            if key_path.startswith("software\\classes") or key_path.endswith("\\components"):
                continue
            _collect_registry(child, ns, attr(child, "Root", "HKLM"), "", registry)
    project.registry = registry

    # ---- 环境变量
    envvars: list[EnvEntry] = []
    for env_elem in root.iter(f"{{{ns}}}Environment" if ns else "Environment"):
        name = attr(env_elem, "Name")
        if name.startswith("*"):
            name = name[1:]
        envvars.append(EnvEntry(name=name, value=attr(env_elem, "Value"),
                                system=attr(env_elem, "System", "yes").lower() == "yes",
                                append=attr(env_elem, "Part", "all").lower() == "last"))
    project.envvars = envvars

    # ---- 安装向导 / 许可协议
    ui_tags = [e for e in root.iter() if _split_tag(e.tag)[1] == "WixUI"]
    loose_ui = [e for e in root.iter() if _split_tag(e.tag)[1] == "UIRef"]
    if ui_tags or loose_ui:
        ids = [attr(e, "Id") for e in ui_tags + loose_ui]
        project.ui_mode = ("feature_tree"
                           if any("FeatureTree" in (i or "") or "Features" == (i or "")
                                  for i in ids)
                           else "install_dir")
    else:
        project.ui_mode = "none"
    for var in root.iter(f"{{{ns}}}WixVariable" if ns else "WixVariable"):
        if attr(var, "Id") == "WixUILicenseRtf":
            project.license_rtf = attr(var, "Value")
        elif attr(var, "Id") == "WixUIDialogBmp":
            project.dialog_bmp = attr(var, "Value")
        elif attr(var, "Id") == "WixUIBannerBmp":
            project.banner_bmp = attr(var, "Value")
    return project


def _collect_registry(elem, ns: str, root_key: str, prefix: str,
                      out: list[RegEntry]) -> None:
    key = elem.get("Key", "")
    full = f"{prefix}\\{key}".lstrip("\\") if key else prefix
    root_key = elem.get("Root", root_key)
    for child in list(elem):
        _, tag = _split_tag(child.tag)
        if tag == "RegistryValue":
            out.append(RegEntry(
                root=root_key, key=full, name=child.get("Name", ""),
                value=child.get("Value", ""),
                kind=_KIND_BY_TYPE.get(child.get("Type", "string").lower(), "string")))
        elif tag == "RegistryKey":
            _collect_registry(child, ns, root_key, full, out)

