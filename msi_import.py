# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""读取现成的 .msi，还原成 WiX GUI 的 Project（反向编辑用）。

只用 Windows 自带的 msi.dll（ctypes 调用 Windows Installer API），
不依赖 pywin32 / msitools，打包进 exe 后照样能用。

能读出来的：产品信息、安装范围、目录树与文件、快捷方式、Registry 表、
Environment 表、是否带安装向导。
读不出来的（MSI 里本来就没有的）：文件在磁盘上的**源路径** —— 只能拿到安装后的
相对路径，所以导入后需要再指定一次源文件目录（GUI 里有「匹配源文件夹…」按钮）。
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import uuid
from ctypes import wintypes
from pathlib import Path

from generator import EnvEntry, FileEntry, Project, RegEntry

MSIDBOPEN_READONLY = 0
_msi = ctypes.WinDLL("msi.dll")

_msi.MsiOpenDatabaseW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p,
                                  ctypes.POINTER(wintypes.HANDLE)]
_msi.MsiOpenDatabaseW.restype = wintypes.UINT
_msi.MsiDatabaseOpenViewW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR,
                                      ctypes.POINTER(wintypes.HANDLE)]
_msi.MsiDatabaseOpenViewW.restype = wintypes.UINT
_msi.MsiViewExecute.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_msi.MsiViewExecute.restype = wintypes.UINT
_msi.MsiViewFetch.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE)]
_msi.MsiViewFetch.restype = wintypes.UINT
_msi.MsiRecordGetStringW.argtypes = [wintypes.HANDLE, wintypes.UINT,
                                     wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
_msi.MsiRecordGetStringW.restype = wintypes.UINT
_msi.MsiRecordGetInteger.argtypes = [wintypes.HANDLE, wintypes.UINT]
_msi.MsiRecordGetInteger.restype = ctypes.c_int
_msi.MsiCloseHandle.argtypes = [wintypes.HANDLE]
_msi.MsiCloseHandle.restype = wintypes.UINT

ERROR_NO_MORE_ITEMS = 259
ERROR_MORE_DATA = 234

# MSI Root 列的取值 → 注册表根键
_ROOT_BY_CODE = {0: "HKCR", 1: "HKCU", 2: "HKLM", 3: "HKU",
                 -1: "HKCR", -2: "HKCU", -3: "HKLM", -4: "HKU"}

_STANDARD_DIRS = {
    "TARGETDIR", "ProgramFilesFolder", "ProgramFiles64Folder",
    "ProgramFiles6432Folder", "ProgramFiles", "LocalAppDataFolder",
    "AppDataFolder", "CommonAppDataFolder", "DesktopFolder",
    "ProgramMenuFolder", "StartMenuFolder", "WindowsFolder", "TempFolder",
    "CommonFilesFolder", "CommonFiles64Folder", "SystemFolder",
    "System64Folder", "SendToFolder", "StartupFolder", "FontsFolder",
}


class MsiReadError(RuntimeError):
    def __init__(self, message: str, code: int = 0):
        super().__init__(message)
        self.code = code


def _record_fields(handle, count: int) -> list[str]:
    out: list[str] = []
    for index in range(1, count + 1):
        needed = wintypes.DWORD(0)
        _msi.MsiRecordGetStringW(handle, index, None, ctypes.byref(needed))
        # 第一次拿到的 needed 不含结尾 NUL；第二次要把缓冲区容量（含 NUL）传进去，
        # 否则会返回 ERROR_MORE_DATA 并且字符串被截掉最后一个字符。
        capacity = needed.value + 2
        buf = ctypes.create_unicode_buffer(capacity)
        size = wintypes.DWORD(capacity)
        _msi.MsiRecordGetStringW(handle, index, buf, ctypes.byref(size))
        out.append(buf.value)
    return out


def _query(db, sql: str, columns: int) -> list[list[str]]:
    view = wintypes.HANDLE()
    code = _msi.MsiDatabaseOpenViewW(db, sql, ctypes.byref(view))
    if code != 0:
        raise MsiReadError(f"MSI 查询失败（{code}）：{sql}", code)
    rows: list[list[str]] = []
    try:
        if _msi.MsiViewExecute(view, None) != 0:
            raise MsiReadError(f"MSI 视图执行失败：{sql}")
        while True:
            record = wintypes.HANDLE()
            code = _msi.MsiViewFetch(view, ctypes.byref(record))
            if code == ERROR_NO_MORE_ITEMS:
                break
            if code != 0:
                raise MsiReadError(f"MSI 取行失败（{code}）：{sql}")
            try:
                rows.append(_record_fields(record, columns))
            finally:
                _msi.MsiCloseHandle(record)
    finally:
        _msi.MsiCloseHandle(view)
    return rows


def _query_optional(db, sql: str, columns: int) -> list[list[str]]:
    """查一个可选表。

    MSI 里没有这张表时 MsiDatabaseOpenView 返回 1615（SQL 无效），
    这时候应当当成「这张表是空的」，而不是把整个导入判失败 ——
    例如没有环境变量的包就没有 Environment 表，没有向导的包就没有 Dialog 表。
    """
    try:
        return _query(db, sql, columns)
    except MsiReadError as exc:
        if exc.code == 1615:
            return []
        raise


def read_properties(path: str | Path) -> dict[str, str]:
    """只读 Property 表（做补丁时要从旧 MSI 里取 ProductCode 等）。"""
    db = _open_db(path)
    try:
        return {row[0]: row[1] for row in
                _query(db, "SELECT `Property`,`Value` FROM `Property`", 2)}
    finally:
        _msi.MsiCloseHandle(db)


def _longname(value: str) -> str:
    """MSI 里的 Short|Long 名称，取长名。"""
    if not value:
        return ""
    return value.split("|")[-1]


def _dir_chain(directories: dict[str, tuple[str, str]], dir_id: str) -> list[str]:
    """把一个 Directory Id 往上走，返回去掉标准目录后的目录名列表（顶层在前）。"""
    names: list[str] = []
    seen: set[str] = set()
    current = dir_id
    while current and current not in seen:
        seen.add(current)
        if current in directories:
            parent, default = directories[current]
            name = _longname(default)
            if name and current not in _STANDARD_DIRS and not current.endswith("Folder"):
                names.append(name)
            current = parent
        elif current in _STANDARD_DIRS or current.endswith("Folder"):
            break
        else:
            break
    names.reverse()
    return names


def _open_db(path: str | Path):
    path = str(path)
    if not os.path.isfile(path):
        raise MsiReadError(f"找不到文件：{path}")
    db = wintypes.HANDLE()
    code = _msi.MsiOpenDatabaseW(path, MSIDBOPEN_READONLY, ctypes.byref(db))
    if code != 0:
        raise MsiReadError(f"打不开 MSI 数据库（{code}）：{path}")
    return db


def read_msi(path: str | Path) -> Project:
    path = str(path)
    db = _open_db(path)
    try:
        props = {row[0]: row[1] for row in _query(db, "SELECT `Property`,`Value` FROM `Property`", 2)}
        directories = {row[0]: (row[1], row[2])
                       for row in _query(db, "SELECT `Directory`,`Directory_Parent`,`DefaultDir` "
                                              "FROM `Directory`", 3)}
        components = {row[0]: row[1]
                      for row in _query(db, "SELECT `Component`,`Directory_` FROM `Component`", 2)}
        files = _query(db, "SELECT `File`,`Component_`,`FileName` FROM `File`", 3)
        shortcuts = _query_optional(db, "SELECT `Shortcut`,`Directory_`,`Name`,`Component_`,`Target` "
                                        "FROM `Shortcut`", 5)
        registry = _query_optional(db, "SELECT `Registry`,`Root`,`Key`,`Name`,`Value` FROM `Registry`", 5)
        envs = _query_optional(db, "SELECT `Environment`,`Name`,`Value` FROM `Environment`", 3)
        dialogs = {row[0] for row in _query_optional(db, "SELECT `Dialog` FROM `Dialog`", 1)}
    finally:
        _msi.MsiCloseHandle(db)

    project = Project(
        product_name=props.get("ProductName", "MyApp"),
        manufacturer=props.get("Manufacturer", "MyCompany"),
        version=props.get("ProductVersion", "1.0.0"),
        upgrade_code=props.get("UpgradeCode", ""),
        scope="perMachine" if props.get("ALLUSERS") in ("1", "2") else "perUser",
    )
    if not project.upgrade_code or len(project.upgrade_code.strip("{}")) != 36:
        project.upgrade_code = "{" + str(uuid.uuid4()).upper() + "}"
    else:
        project.upgrade_code = "{" + project.upgrade_code.strip("{}").upper() + "}"

    # ---- 文件
    entries: list[FileEntry] = []
    file_by_id: dict[str, tuple[str, str]] = {}
    for file_id, component_id, file_name in files:
        name = _longname(file_name)
        chain = _dir_chain(directories, components.get(component_id, ""))
        # 链上第一个是安装根目录（产品目录），不算进相对路径
        relative = "/".join(chain[1:] + [name]) if len(chain) > 1 else name
        file_by_id[file_id] = (name, relative)
        entries.append(FileEntry(source=relative.replace("/", os.sep), relative=relative))

    # ---- 快捷方式：标到对应文件上
    for _sid, _sdir, _sname, component_id, target in shortcuts:
        target = (target or "").strip()
        if target.startswith("[!"):
            file_id = target[2:].split("]")[0]
            if file_id in file_by_id:
                _mark_shortcut(entries, file_by_id[file_id][1])
            continue
        # 形如 [INSTALLFOLDER]game.exe 或 [dir]sub\file.exe
        tail = target.split("]", 1)[-1].lstrip("\\") if "]" in target else target
        if tail:
            _mark_shortcut(entries, tail.replace("\\", "/"))

    project.files = entries

    # ---- 注册表
    for _rid, root, key, name, value in registry:
        try:
            root_code = int(root)
        except ValueError:
            root_code = 2
        root_key = _ROOT_BY_CODE.get(root_code, "HKLM")
        lower_key = (key or "").lower()
        if lower_key.startswith("software\\classes"):
            continue        # 文件关联由界面单独管，别重复导入
        if lower_key.endswith("\\components"):
            continue        # 本工具给环境变量写的 KeyPath 标记
        if name and name.lower().startswith(("startmenu", "desktop")):
            continue        # 快捷方式的 KeyPath 标记
        raw = value or ""
        if raw.startswith("#"):
            body = raw[1:]
            try:
                kind, text = "integer", str(int(body.lstrip("x"), 16) if body.lower().startswith("x") else int(body))
            except ValueError:
                kind, text = "string", raw
        elif raw.startswith("%"):
            kind, text = "expandable", raw.lstrip("%")
        else:
            kind, text = "string", raw
        project.registry.append(RegEntry(root=root_key, key=key or "",
                                         name=name if name != "." else "",
                                         value=text, kind=kind))

    # ---- 环境变量（MSI Environment 表的 Name 带 = + - * 前缀）
    for _eid, name, value in envs:
        if not name:
            continue
        system = name.startswith("*")
        append = name.startswith("+")
        clean = name.lstrip("=+-*!").strip("*")
        project.envvars.append(EnvEntry(name=clean, value=value or "",
                                        system=system, append=append))

    if "InstallDirDlg" in dialogs or "WIXUI_INSTALLDIR" in props:
        project.ui_mode = "install_dir"
    elif "CustomizeDlg" in dialogs or "FeaturesDlg" in dialogs:
        project.ui_mode = "feature_tree"
    else:
        project.ui_mode = "none"
    return project


def _mark_shortcut(entries: list[FileEntry], relative: str) -> None:
    relative = relative.replace("\\", "/").strip("/")
    for entry in entries:
        if (entry.relative or entry.name).replace("\\", "/").strip("/").lower() == relative.lower():
            entry.shortcut = True
            return
    base = os.path.basename(relative).lower()
    for entry in entries:
        if entry.name.lower() == base:
            entry.shortcut = True
            return


def fill_sources(project: Project, folder: str) -> tuple[int, int]:
    """把 project 里还没源文件的条目，按安装相对路径在 folder 下找同名文件。

    返回 (匹配成功数, 仍未匹配数)。
    """
    base = Path(folder)
    hit = 0
    miss = 0
    for entry in project.files:
        if entry.source and os.path.isfile(entry.source):
            continue
        candidates = []
        if entry.relative:
            candidates.append(base / entry.relative.replace("/", os.sep))
        candidates.append(base / entry.name)
        found = next((c for c in candidates if c.is_file()), None)
        if found is None:
            # 兜底：按文件名递归找一次
            found = next((p for p in base.rglob(entry.name) if p.is_file()), None)
        if found is None:
            miss += 1
        else:
            entry.source = str(found)
            hit += 1
    return hit, miss


def extract_msi(msi_path: str | Path, target_dir: str | Path, log=print) -> tuple[int, int]:
    """把 MSI 里的文件解包到目录（管理安装 msiexec /a，不需要管理员权限）。

    返回 (解出的文件数, 字节数)。
    """
    msi = Path(msi_path).resolve()
    target = Path(target_dir).resolve()
    if not msi.is_file():
        raise MsiReadError(f"找不到文件：{msi}")
    target.mkdir(parents=True, exist_ok=True)
    log_path = target.parent / f"_extract_{msi.stem}.log"
    cmd = ["msiexec", "/a", str(msi), "/qn", f"TARGETDIR={target}",
           "/l*v", str(log_path)]
    log("$ " + " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                          creationflags=0x08000000)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()
        raise MsiReadError(
            f"解包失败（msiexec 返回 {proc.returncode}）："
            + (tail[-1] if tail else f"日志见 {log_path}"))
    files = [p for p in target.rglob("*") if p.is_file()]
    total = sum(p.stat().st_size for p in files)
    log(f"[OK] 解出 {len(files)} 个文件，共 {total:,} 字节")
    return len(files), total


