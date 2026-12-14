# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""MSI 数据库自由编辑（Orca 那种表编辑器）与 .mst 变换。

全部走 Windows 自带 msi.dll，函数原型与常量都按 MSDN 声明，
不依赖 pywin32 / msitools，打包进 exe 也能用。

能力：
  * list_tables / table_columns / primary_keys / read_rows —— 看任意表
  * apply_changes —— 对一个副本做 INSERT / UPDATE / DELETE，然后提交
  * generate_transform —— 两个 MSI 的差量写成 .mst
  * apply_transform —— 把 .mst 套到某个 MSI 上（预览/验证用）
"""

from __future__ import annotations

import ctypes
import os
import shutil
from ctypes import wintypes
from pathlib import Path

_msi = ctypes.WinDLL("msi.dll")

HANDLE = wintypes.HANDLE
DWORD = wintypes.DWORD

MSIDBOPEN_READONLY = 0
MSIDBOPEN_TRANSACT = 1
MSIDBOPEN_DIRECT = 2
ERROR_NO_MORE_ITEMS = 259
MSICOLINFO_NAMES = 0
MSICOLINFO_TYPES = 1
MSIMODIFY_VALIDATE = 8
MSITRANSFORM_ERROR_VIEWTRANSFORM = 0x00000100


class MsiTableError(RuntimeError):
    """MSI 表操作失败。"""


def _decl(name: str, restype, argtypes) -> None:
    fn = getattr(_msi, name)
    fn.restype = restype
    fn.argtypes = argtypes


_decl("MsiOpenDatabaseW", ctypes.c_uint,
      [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(HANDLE)])
_decl("MsiDatabaseOpenViewW", ctypes.c_uint,
      [HANDLE, wintypes.LPCWSTR, ctypes.POINTER(HANDLE)])
_decl("MsiViewExecute", ctypes.c_uint, [HANDLE, HANDLE])
_decl("MsiViewFetch", ctypes.c_uint, [HANDLE, ctypes.POINTER(HANDLE)])
_decl("MsiViewClose", ctypes.c_uint, [HANDLE])
_decl("MsiViewGetColumnInfo", ctypes.c_uint, [HANDLE, ctypes.c_int, ctypes.POINTER(HANDLE)])
_decl("MsiDatabaseGetPrimaryKeysW", ctypes.c_uint,
      [HANDLE, wintypes.LPCWSTR, ctypes.POINTER(HANDLE)])
_decl("MsiDatabaseCommit", ctypes.c_uint, [HANDLE])
_decl("MsiDatabaseGenerateTransformW", ctypes.c_uint,
      [HANDLE, HANDLE, wintypes.LPCWSTR, ctypes.c_int, ctypes.c_int])
_decl("MsiCreateTransformSummaryInfoW", ctypes.c_uint,
      [HANDLE, HANDLE, wintypes.LPCWSTR, ctypes.c_int, ctypes.c_int])
_decl("MsiDatabaseApplyTransformW", ctypes.c_uint,
      [HANDLE, wintypes.LPCWSTR, ctypes.c_int])
_decl("MsiCreateRecord", HANDLE, [ctypes.c_uint])
_decl("MsiRecordSetStringW", ctypes.c_uint, [HANDLE, ctypes.c_uint, wintypes.LPCWSTR])
_decl("MsiRecordGetFieldCount", ctypes.c_uint, [HANDLE])
_decl("MsiCloseHandle", ctypes.c_uint, [HANDLE])

_msi.MsiRecordGetStringW.restype = ctypes.c_uint
_msi.MsiRecordGetStringW.argtypes = [HANDLE, ctypes.c_uint, wintypes.LPWSTR,
                                     ctypes.POINTER(DWORD)]


# ---------------------------------------------------------------- 基础设施
def _check(code: int, what: str) -> None:
    if code != 0:
        raise MsiTableError(f"{what} 失败（MSI 错误 {code}）")


def open_db(path: str | Path, mode: int = MSIDBOPEN_READONLY):
    path = str(path)
    if not os.path.isfile(path):
        raise MsiTableError(f"找不到文件：{path}")
    db = HANDLE()
    _check(_msi.MsiOpenDatabaseW(path, ctypes.c_void_p(mode), ctypes.byref(db)),
           f"打开数据库 {Path(path).name}")
    return db


def close(handle) -> None:
    if handle:
        _msi.MsiCloseHandle(handle)


def _record_strings(record, count: int) -> list[str]:
    out: list[str] = []
    for index in range(1, count + 1):
        needed = DWORD(0)
        _msi.MsiRecordGetStringW(record, index, None, ctypes.byref(needed))
        capacity = needed.value + 2
        buf = ctypes.create_unicode_buffer(capacity)
        size = DWORD(capacity)
        _msi.MsiRecordGetStringW(record, index, buf, ctypes.byref(size))
        out.append(buf.value)
    return out


def _query(db, sql: str, params: list[str] | None = None) -> tuple[list[str], list[list[str]]]:
    """执行查询，返回 (列名, 行)。params 支持 ? 占位（只用于 execute 类语句）。"""
    view = HANDLE()
    _check(_msi.MsiDatabaseOpenViewW(db, sql, ctypes.byref(view)), f"打开视图：{sql}")
    columns: list[str] = []
    rows: list[list[str]] = []
    try:
        record = None
        if params is not None:
            record = _msi.MsiCreateRecord(len(params))
            for index, value in enumerate(params, start=1):
                _msi.MsiRecordSetStringW(record, index, value)
        try:
            _check(_msi.MsiViewExecute(view, record), f"执行：{sql}")
        finally:
            if record:
                _msi.MsiCloseHandle(record)

        info = HANDLE()
        is_select = sql.lstrip().upper().startswith("SELECT")
        if is_select and _msi.MsiViewGetColumnInfo(view, MSICOLINFO_NAMES,
                                                   ctypes.byref(info)) == 0:
            try:
                columns = _record_strings(info, _msi.MsiRecordGetFieldCount(info))
            finally:
                _msi.MsiCloseHandle(info)

        if not is_select:
            return columns, rows          # UPDATE/INSERT/DELETE 不取行

        while True:
            row = HANDLE()
            code = _msi.MsiViewFetch(view, ctypes.byref(row))
            if code == ERROR_NO_MORE_ITEMS:
                break
            if code != 0:
                raise MsiTableError(f"取行失败（{code}）：{sql}")
            try:
                rows.append(_record_strings(row, _msi.MsiRecordGetFieldCount(row)))
            finally:
                _msi.MsiCloseHandle(row)
    finally:
        _msi.MsiViewClose(view)
        _msi.MsiCloseHandle(view)
    return columns, rows


# ---------------------------------------------------------------- 读
def list_tables(msi_path: str | Path) -> list[str]:
    db = open_db(msi_path)
    try:
        _, rows = _query(db, "SELECT `Name` FROM `_Tables`")
        return sorted(row[0] for row in rows if row and row[0])
    finally:
        close(db)


def _columns_of(db, table: str) -> list[str]:
    view = HANDLE()
    _check(_msi.MsiDatabaseOpenViewW(db, f"SELECT * FROM `{table}`",
                                     ctypes.byref(view)), "打开表")
    info = HANDLE()
    try:
        _check(_msi.MsiViewGetColumnInfo(view, MSICOLINFO_NAMES, ctypes.byref(info)),
               "取列名")
        return _record_strings(info, _msi.MsiRecordGetFieldCount(info))
    finally:
        close(info)
        _msi.MsiCloseHandle(view)


def table_columns(msi_path: str | Path, table: str) -> list[str]:
    """只取列名，不拉数据。"""
    db = open_db(msi_path)
    try:
        return _columns_of(db, table)
    finally:
        close(db)


def primary_keys(msi_path: str | Path, table: str) -> list[str]:
    db = open_db(msi_path)
    try:
        info = HANDLE()
        code = _msi.MsiDatabaseGetPrimaryKeysW(db, table, ctypes.byref(info))
        if code != 0 or not info:
            return []
        try:
            return _record_strings(info, _msi.MsiRecordGetFieldCount(info))
        finally:
            _msi.MsiCloseHandle(info)
    finally:
        close(db)


def read_table(msi_path: str | Path, table: str, limit: int = 0) -> tuple[list[str], list[list[str]]]:
    """返回 (列名, 行)。limit>0 时只取前 N 行（大表别一次拉太多）。"""
    db = open_db(msi_path)
    try:
        view = HANDLE()
        _check(_msi.MsiDatabaseOpenViewW(db, f"SELECT * FROM `{table}`",
                                         ctypes.byref(view)), "打开表")
        columns: list[str] = []
        rows: list[list[str]] = []
        info = HANDLE()
        try:
            _check(_msi.MsiViewGetColumnInfo(view, MSICOLINFO_NAMES, ctypes.byref(info)),
                   "取列名")
            columns = _record_strings(info, _msi.MsiRecordGetFieldCount(info))
        finally:
            close(info)
        try:
            _check(_msi.MsiViewExecute(view, None), f"执行查询 {table}")
            while True:
                row = HANDLE()
                code = _msi.MsiViewFetch(view, ctypes.byref(row))
                if code == ERROR_NO_MORE_ITEMS:
                    break
                if code != 0:
                    raise MsiTableError(f"取行失败（{code}）：{table}")
                try:
                    rows.append(_record_strings(row, _msi.MsiRecordGetFieldCount(row)))
                finally:
                    _msi.MsiCloseHandle(row)
                if limit and len(rows) >= limit:
                    break
        finally:
            _msi.MsiViewClose(view)
            _msi.MsiCloseHandle(view)
        return columns, rows
    finally:
        close(db)


# ---------------------------------------------------------------- 写
def apply_changes(msi_path: str | Path, table: str,
                  deletes: list[list[str]], updates: list[tuple[list[str], list[str]]],
                  inserts: list[list[str]], keys: list[str]) -> None:
    """对一个 MSI 副本做增删改，然后提交。

    deletes: 每项是被删行的主键值（顺序同 keys）
    updates: [(主键值列表, 新整行值列表)]
    inserts: [整行值列表]
    行的列顺序必须与 read_table 返回的 columns 一致。
    """
    if not keys:
        raise MsiTableError(f"表 {table} 没有主键，无法安全地改行。")
    db = open_db(msi_path, MSIDBOPEN_TRANSACT)
    try:
        columns = _columns_of(db, table)
        index_of = {name: i for i, name in enumerate(columns)}

        where = " AND ".join(f"`{k}`=?" for k in keys)

        for key_values in deletes:
            _query(db, f"DELETE FROM `{table}` WHERE {where}", list(key_values))

        for key_values, row in updates:
            set_cols = [c for c in columns if c not in keys]
            assignments = ",".join(f"`{c}`=?" for c in set_cols)
            params = [row[index_of[c]] for c in set_cols] + list(key_values)
            _query(db, f"UPDATE `{table}` SET {assignments} WHERE {where}", params)

        for row in inserts:
            placeholders = ",".join("?" for _ in columns)
            cols = ",".join(f"`{c}`" for c in columns)
            _query(db, f"INSERT INTO `{table}` ({cols}) VALUES ({placeholders})",
                   [row[index_of[c]] for c in columns])

        _check(_msi.MsiDatabaseCommit(db), "提交数据库")
    finally:
        close(db)


# ---------------------------------------------------------------- 变换
def generate_transform(reference_msi: str | Path, data_msi: str | Path,
                       out_mst: str | Path) -> Path:
    """把 reference → data 的差量写成 .mst（msitran 的等价实现）。"""
    ref = Path(reference_msi).resolve()
    data = Path(data_msi).resolve()
    out = Path(out_mst).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    h_ref = open_db(ref)
    h_data = open_db(data)
    try:
        _check(_msi.MsiDatabaseGenerateTransformW(h_ref, h_data, str(out), 0, 0),
               "生成变换")
        # 摘要信息：不做 ICE 校验，错误条件用宽松值
        _msi.MsiCreateTransformSummaryInfoW(h_ref, h_data, str(out), 0, 0)
    finally:
        close(h_ref)
        close(h_data)
    if not out.is_file():
        raise MsiTableError("变换文件没有生成。")
    return out


def read_transform(mst_path: str | Path, table: str = "Property") -> tuple[list[str], list[list[str]]]:
    """.mst 内部就是带 patchfile 标记的数据库，用 MSIDBOPEN_PATCHFILE 读它。

    用来验证变换里到底写了什么（谁被改了、改成了什么）。
    """
    path = Path(mst_path).resolve()
    if not path.is_file():
        raise MsiTableError(f"找不到变换文件：{path}")
    db = HANDLE()
    # MSIDBOPEN_PATCHFILE = 32，和 READONLY 组合
    _check(_msi.MsiOpenDatabaseW(str(path), ctypes.c_void_p(32), ctypes.byref(db)),
           f"打开变换 {path.name}")
    try:
        return _query(db, f"SELECT * FROM `{table}`")
    finally:
        close(db)


def apply_transform(msi_path: str | Path, mst_path: str | Path,
                    out_msi: str | Path | None = None) -> Path:
    """把 .mst 套到一个 MSI 副本上，返回副本路径（用于验证变换）。

    注意：Windows Installer 允许在事务提交时把变换「落盘」到副本，
    但只有「不新增文件/媒体」的变换才能提交成功；带新文件的变换请走 .msp。
    """
    src = Path(msi_path).resolve()
    dst = Path(out_msi).resolve() if out_msi else src.with_name(src.stem + "-applied.msi")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    db = HANDLE()
    _check(_msi.MsiOpenDatabaseW(str(dst), ctypes.c_void_p(MSIDBOPEN_DIRECT),
                                 ctypes.byref(db)), "打开副本")
    try:
        _check(_msi.MsiDatabaseApplyTransformW(db, str(Path(mst_path).resolve()), 0),
               "应用变换")
        commit = _msi.MsiDatabaseCommit(db)
        if commit != 0:
            # 1627：变换里有新增文件/媒体，数据库层面落不了盘——那是 .msp 的活儿
            raise MsiTableError(
                f"提交变换失败（{commit}）。如果这份变换新增了文件，请改用增量补丁 .msp。")
    finally:
        close(db)
    return dst
