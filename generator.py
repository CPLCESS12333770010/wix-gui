# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""WiX 源文件（.wxs）生成器。

支持两种输出：WiX v3（2006/wi 命名空间，candle+light）与 WiX v4/v5
（http://wixtoolset.org/schemas/v4/wxs，wix.exe build）。
"""

from __future__ import annotations

import os
import posixpath
import uuid
from dataclasses import dataclass, field
from xml.sax.saxutils import escape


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
class Project:
    """安装包工程描述。"""

    product_name: str = "MyApp"
    manufacturer: str = "MyCompany"
    version: str = "1.0.0"
    upgrade_code: str = ""          # 大写的 GUID
    install_dir_name: str = ""      # 默认与产品名同名
    scope: str = "perMachine"       # perMachine / perUser
    files: list[FileEntry] = field(default_factory=list)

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
def build_wxs_v4(project: Project) -> str:
    comps = _components(project)
    ordered_dirs, dir_map = _dir_plan(project)
    lines: list[str] = []
    add = lines.append

    add('<?xml version="1.0" encoding="utf-8"?>')
    add('<!-- 由 WiX GUI 生成，WiX v4/v5 语法 -->')
    add('<Wix xmlns="http://wixtoolset.org/schemas/v4/wxs">')
    add(
        f'  <Package Name="{escape(project.product_name)}" '
        f'Manufacturer="{escape(project.manufacturer)}" '
        f'Version="{escape(project.version)}" '
        f'UpgradeCode="{project.upgrade_code}" '
        f'Language="2052" Compressed="yes" Scope="{project.scope}">'
    )
    add('    <MajorUpgrade DowngradeErrorMessage="已安装更新版本，请先卸载。" />')
    add('    <MediaTemplate EmbedCab="yes" />')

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

    add('</Wix>')
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- v3
def build_wxs_v3(project: Project) -> str:
    comps = _components(project)
    ordered_dirs, dir_map = _dir_plan(project)
    lines: list[str] = []
    add = lines.append

    add('<?xml version="1.0" encoding="utf-8"?>')
    add('<!-- 由 WiX GUI 生成，WiX v3 语法（candle + light） -->')
    add('<Wix xmlns="http://schemas.microsoft.com/wix/2006/wi">')
    add(
        f'  <Product Id="*" Name="{escape(project.product_name)}" '
        f'Language="2052" Version="{escape(project.version)}" '
        f'Manufacturer="{escape(project.manufacturer)}" '
        f'UpgradeCode="{project.upgrade_code}">'
    )
    add(f'    <Package InstallerVersion="500" Compressed="yes" InstallScope="{project.scope}" />')
    add('    <MajorUpgrade DowngradeErrorMessage="已安装更新版本，请先卸载。" />')
    add('    <MediaTemplate EmbedCab="yes" />')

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

    add('</Wix>')
    return "\n".join(lines) + "\n"
