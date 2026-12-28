# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""调用 WiX 工具链把 .wxs 编译成 .msi。

自动识别两种环境：
  * WiX v4 / v5 / v6 / v7 —— 单命令 `wix build`（当前的 dotnet tool 就是 7.0.1）
  * WiX v3 —— `candle.exe` + `light.exe` 两步
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
UI_EXT = "WixToolset.UI.wixext"


@dataclass
class Toolchain:
    """当前可用的 WiX 工具链信息。"""

    kind: str = "none"        # "v4" | "v3" | "none"
    detail: str = "未检测到 WiX 工具链"

    @property
    def ok(self) -> bool:
        return self.kind != "none"


_cached: Toolchain | None = None


def _app_dir() -> Path:
    """打包后是 exe 所在目录；源码运行时是脚本目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _search_dirs() -> list[Path]:
    dirs = [_app_dir(), Path(__file__).resolve().parent]
    meipass = getattr(sys, "_MEIPASS", None)      # onefile 解包目录
    if meipass:
        dirs.append(Path(meipass))
    unique: list[Path] = []
    for d in dirs:
        if d not in unique:
            unique.append(d)
    return unique


def find_bundled_wix() -> str | None:
    """随包 WiX：<应用目录>\\wix-tools\\wix.exe（或 wix-tools\\any\\wix.exe）"""
    for base in _search_dirs():
        for sub in ("wix-tools", "wix-tools/any", "wix-tools/net8.0"):
            for name in ("wix.exe", "wix"):
                candidate = base / sub / name
                if candidate.is_file():
                    return str(candidate)
    return None


def find_bundled_ext(name: str) -> str | None:
    """随包的 WiX 扩展 dll：<应用目录>\\wix-tools\\extensions\\<name>.dll。

    WiX 4+ 按名字（`-ext WixToolset.UI.wixext`）解析时，会去
    %USERPROFILE%\\.wix\\extensions 找缓存，没有就从 nuget.org 现下。
    别人的机器上既没缓存又下不动 nuget，就会报「找不到文件 … wixext」。
    所以我们把 dll 一起打进包，直接传 dll 的绝对路径，彻底不联网。
    """
    for base in _search_dirs():
        for sub in ("wix-tools/extensions", "wix-tools/extensions/wixext7",
                    "wix-tools/any/extensions", "extensions", "wixext"):
            candidate = base / sub / f"{name}.dll"
            if candidate.is_file():
                return str(candidate)
    return None


def _ext_arg(ext: str) -> str:
    """扩展参数：有随包 dll 就用绝对路径，没有才退回按名字（需要联网/缓存）。"""
    return find_bundled_ext(ext) or ext


def detect(refresh: bool = False) -> Toolchain:
    global _cached
    if _cached is not None and not refresh:
        return _cached

    bundled = find_bundled_wix()
    if bundled:
        version = "?"
        try:
            proc = subprocess.run([bundled, "--version"], capture_output=True, text=True,
                                  timeout=90, creationflags=CREATE_NO_WINDOW)
            version = proc.stdout.strip().splitlines()[0] if proc.stdout.strip() else "?"
        except Exception as exc:                      # noqa: BLE001
            version = f"读取版本失败: {exc}"
        _cached = Toolchain("v4", f"随包 WiX {version}（{bundled}）")
        return _cached

    wix = shutil.which("wix")
    if wix:
        version = "?"
        try:
            proc = subprocess.run([wix, "--version"], capture_output=True, text=True,
                                  timeout=60, creationflags=CREATE_NO_WINDOW)
            version = proc.stdout.strip().splitlines()[0] if proc.stdout.strip() else "?"
        except Exception as exc:                      # noqa: BLE001
            version = f"读取版本失败: {exc}"
        _cached = Toolchain("v4", f"WiX {version}（wix build，{wix}）")
        return _cached

    candle = shutil.which("candle.exe") or shutil.which("candle")
    light = shutil.which("light.exe") or shutil.which("light")
    if candle and light:
        _cached = Toolchain("v3", f"WiX v3（candle + light，{os.path.dirname(candle)}）")
        return _cached

    _cached = Toolchain("none", "未检测到 WiX。请安装 dotnet tool install --global wix")
    return _cached


def wxs_syntax(refresh: bool = False) -> str:
    """按已安装工具链决定生成哪种语法。"""
    return "v3" if detect(refresh=refresh).kind == "v3" else "v4"


class BuildError(RuntimeError):
    pass


def run_step(args: list[str], cwd: Path, log) -> int:
    log("$ " + " ".join(args))
    proc = subprocess.Popen(
        args, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        log(line.rstrip("\r\n"))
    return proc.wait()


def accept_eula(wix: str) -> None:
    """WiX 5+ 首次构建前要接受 EULA（wixN 标识）。已接受过则无副作用。"""
    for eula_id in ("wix7", "wix6", "wix5", "wix4"):
        try:
            proc = subprocess.run([wix, "eula", "accept", eula_id],
                                  capture_output=True, text=True, timeout=60,
                                  creationflags=CREATE_NO_WINDOW)
            if proc.returncode == 0:
                return
        except Exception:                             # noqa: BLE001
            continue


def build_msi(wxs_path: str | Path, msi_path: str | Path, log=print,
              extensions: tuple[str, ...] = (), loc: str | Path | None = None) -> Path:
    """编译 wxs → msi，返回产物路径。log 是接收每一行日志的回调。

    extensions 只在 WiX v4+ 下以 `-ext 名字` 传入（V3 用 WixUIExtension 老名字，已内置）。
    loc 是可选的 .wxl 本地化文件（用来改欢迎页标题等界面文案）。
    """
    wxs = Path(wxs_path).resolve()
    msi = Path(msi_path).resolve()
    if not wxs.is_file():
        raise BuildError(f"找不到 wxs 文件：{wxs}")
    msi.parent.mkdir(parents=True, exist_ok=True)

    tool = detect(refresh=True)
    if not tool.ok:
        raise BuildError(tool.detail)

    work = msi.parent

    if tool.kind == "v4":
        wix = find_bundled_wix() or shutil.which("wix") or "wix"
        accept_eula(wix)
        args = [wix, "build", str(wxs), "-o", str(msi), "-arch", "x64",
                "-culture", "zh-CN"]
        if loc:
            args += ["-loc", str(loc)]
        for ext in extensions:
            args += ["-ext", _ext_arg(ext)]
        if find_bundled_wix():
            # 随包 wix：让它别把扩展又下到用户目录里
            log(f"$ 扩展：{', '.join(_ext_arg(e) for e in extensions) or '（无）'}")
        if run_step(args, work, log) != 0 or not msi.is_file():
            raise BuildError("wix build 失败，请查看上面的日志。")
        return msi

    # WiX v3 两步走
    wixobj = msi.with_suffix(".wixobj")
    candle = shutil.which("candle.exe") or "candle.exe"
    light = shutil.which("light.exe") or "light.exe"
    if run_step([candle, str(wxs), "-out", str(wixobj), "-arch", "x64"], work, log) != 0:
        raise BuildError("candle 编译失败，请查看上面的日志。")
    if run_step([light, str(wixobj), "-out", str(msi), "-ext", "WixUIExtension"], work, log) != 0:
        raise BuildError("light 链接失败，请查看上面的日志。")
    if not msi.is_file():
        raise BuildError("light 没有生成 msi。")
    return msi


BA_EXT = "WixToolset.BootstrapperApplications.wixext"


def build_bundle(bundle_wxs: str | Path, exe_path: str | Path, log=print) -> Path:
    """用 Burn 把 msi 包成单个 .exe 引导安装程序。仅 WiX v4+。"""
    wxs = Path(bundle_wxs).resolve()
    exe = Path(exe_path).resolve()
    tool = detect(refresh=True)
    if tool.kind != "v4":
        raise BuildError("引导安装包（.exe）需要 WiX v4 及以上。")
    wix = find_bundled_wix() or shutil.which("wix") or "wix"
    accept_eula(wix)
    exe.parent.mkdir(parents=True, exist_ok=True)
    args = [wix, "build", str(wxs), "-o", str(exe), "-arch", "x64", "-ext", _ext_arg(BA_EXT)]
    if run_step(args, exe.parent, log) != 0 or not exe.is_file():
        raise BuildError("wix build（引导包）失败，请查看上面的日志。")
    return exe
