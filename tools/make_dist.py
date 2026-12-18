# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
"""一键打包：把 Python + Qt6(PySide6) + WiX 工具链 全部收进一个发行目录。

用法：
    python tools/make_dist.py                 # 目录版（推荐，LGPL 友好）
    python tools/make_dist.py --onefile       # 单文件 exe
    python tools/make_dist.py --no-zip        # 不压缩

产物：
    dist/wix-gui/               可直接拷走的绿色目录
    dist/wix-gui-<ver>-win64.zip
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DIST = ROOT / "dist"
BUILD = ROOT / "build"
APP = "wix-gui"

# WiX 工具链来源（dotnet tool 安装位置），找不到时可以 -wix 指定
WIX_STORE = Path(os.environ.get("USERPROFILE", "")) / ".dotnet" / "tools" / ".store" / "wix"
WIX_FALLBACKS = [
    Path(r"C:\Program Files\WiX Toolset v3.14\bin"),
    Path(r"C:\Program Files (x86)\WiX Toolset v3.11\bin"),
]

NOTICES = """THIRD-PARTY NOTICES
===================

wix-gui 本身由 AI（豆包）根据作者需求生成，作者不主张独立开发（见 AI-GENERATED.md）。

本发行目录中随附的第三方组件及其许可：

1. PySide6 / Qt 6
   许可：LGPL-3.0（部分模块另有许可）
   形态：以动态库（Qt6*.dll）形式随包分发，未修改。
   你的权利：可以替换本目录下的 Qt 动态库以使用自行编译/修改的版本，
             替换方式即直接用同名 DLL 覆盖。
   源码获取：https://download.qt.io/official_releases/QtForPython/
             https://code.qt.io/cgit/pyside/pyside-setup.git/

2. WiX Toolset 7.0.1
   许可：Microsoft Reciprocal License (MS-RL)，附 OSMFEULA.txt
   形态：未修改，位于 wix-tools\\ 目录，仅以命令行子进程方式调用。
   说明：wix-tools 目标框架为 .NET 8，运行需要机器上有 .NET 运行时
         （Windows 10/11 常见环境已具备；缺失时请安装 .NET Desktop Runtime 8+）。

3. WiX 扩展：WixToolset.UI.wixext、WixToolset.BootstrapperApplications.wixext
   许可：Microsoft Reciprocal License (MS-RL)
   形态：未修改，位于 wix-tools\\extensions\\ 目录，仅由 wix.exe 加载。
   说明：随包提供是为了让没有网络、没有扩展缓存的机器也能生成带安装向导的 MSI。

4. Python 运行时（PyInstaller 打包内含）
   许可：PSF License Agreement

5. PyInstaller 引导代码
   许可：GPL-2.0 with bootloader exception（对打包产物无传染性）
"""


# 明确不需要的 Qt 二进制（PySide6 钩子会无脑全收，只能打包后删）
PRUNE_PATTERNS = [
    "Qt6Quick*", "Qt6Qml*", "Qt6Pdf*", "Qt6Charts*", "Qt6DataVisualization*",
    "Qt6Multimedia*", "Qt63D*", "Qt6Designer*", "Qt6Test*", "Qt6Sql*", "Qt6Help*",
    "Qt6UiTools*", "Qt6RemoteObjects*", "Qt6Scxml*", "Qt6OpenGL*", "Qt6Positioning*",
    "Qt6SerialPort*", "Qt6Bluetooth*", "Qt6Sensors*", "Qt6TextToSpeech*",
    "Qt6WebEngine*", "Qt6WebSockets*", "Qt6WebChannel*", "Qt6WebView*",
    "plugins/designer", "plugins/qmltooling", "plugins/renderers",
]


def prune_qt(app_dir: Path) -> int:
    """删掉用不到的 Qt 模块，返回省下的字节数。"""
    pyside = app_dir / "_internal" / "PySide6"
    if not pyside.is_dir():
        return 0
    saved = 0

    def drop(path: Path) -> None:
        nonlocal saved
        try:
            saved += path.stat().st_size
            path.unlink()
        except OSError:
            pass

    for pattern in PRUNE_PATTERNS:
        for match in pyside.glob(pattern):
            if match.is_file():
                drop(match)
            elif match.is_dir():
                saved += sum(f.stat().st_size for f in match.rglob("*") if f.is_file())
                shutil.rmtree(match, ignore_errors=True)

    qml_dir = pyside / "qml"
    if qml_dir.is_dir():
        saved += sum(f.stat().st_size for f in qml_dir.rglob("*") if f.is_file())
        shutil.rmtree(qml_dir, ignore_errors=True)

    return saved


def run(args: list[str], cwd: Path = ROOT) -> None:
    print("$", " ".join(args))
    code = subprocess.call(args, cwd=str(cwd))
    if code != 0:
        raise SystemExit(f"命令失败（退出码 {code}）：{' '.join(args)}")


def find_wix_tools(explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit)
        return p if p.is_dir() else None
    if WIX_STORE.is_dir():
        versions = sorted((d for d in WIX_STORE.iterdir() if d.is_dir()),
                          key=lambda d: d.name, reverse=True)
        for version in versions:
            candidate = version / "wix" / version.name / "tools"
            if candidate.is_dir():
                # dotnet tool 的真实二进制在 tools\<tfm>\any\ 里
                for sub in ("net8.0/any", "net8.0", "net6.0/any", "net6.0"):
                    inner = candidate / sub
                    if (inner / "wix.exe").is_file() or (inner / "wix.dll").is_file():
                        return inner
                for inner in candidate.rglob("wix.exe"):
                    return inner.parent
                return candidate
    for fallback in WIX_FALLBACKS:
        if fallback.is_dir():
            return fallback
    return None


def kill_running_app() -> None:
    """打包前先结束正在运行的 wix-gui，否则 dist 目录被占用、删不掉（WinError 32）。"""
    if sys.platform != "win32":
        return
    try:
        code = subprocess.run(["taskkill", "/IM", f"{APP}.exe", "/F"],
                              capture_output=True, timeout=30).returncode
        if code == 0:
            print("已结束正在运行的 wix-gui.exe（它会锁住 dist 目录）")
    except Exception:                                 # noqa: BLE001
        pass


EXT_NAMES = ("WixToolset.UI.wixext", "WixToolset.BootstrapperApplications.wixext")
EXT_CACHE = Path(os.environ.get("USERPROFILE", "")) / ".wix" / "extensions"


def _cached_ext_dll(name: str) -> Path | None:
    base = EXT_CACHE / name
    if not base.is_dir():
        return None
    hits = sorted(base.rglob(f"{name}.dll"))
    return hits[-1] if hits else None


def bundle_extensions(target: Path, wix_tools: Path | None) -> list[Path]:
    """把 WiX 扩展 dll 拷进包里，让离线机器也能勾「安装向导」。

    wix 按名字解析扩展时只认 %USERPROFILE%\\.wix\\extensions 缓存，没有就联网下。
    这里优先用本机缓存；缓存也没有就用随包 wix 先 `extension add -g` 拉一份。
    """
    target.mkdir(parents=True, exist_ok=True)
    out: list[Path] = []
    for name in EXT_NAMES:
        dll = _cached_ext_dll(name)
        if dll is None and wix_tools is not None:
            wix = wix_tools / "wix.exe"
            if not wix.is_file():
                wix = wix_tools / "any" / "wix.exe"
            if wix.is_file():
                subprocess.call([str(wix), "extension", "add", "-g", name])
                dll = _cached_ext_dll(name)
        if dll is not None:
            shutil.copy2(dll, target / dll.name)
            out.append(target / dll.name)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--onefile", action="store_true", help="打成单个 exe")
    parser.add_argument("--no-zip", action="store_true", help="不生成 zip")
    parser.add_argument("--no-slim", action="store_true", help="不裁剪未用到的 Qt 模块")
    parser.add_argument("--icon", default=str(ROOT / "assets" / "wix-gui.ico"),
                        help="exe 图标路径（默认 assets\\wix-gui.ico）")
    parser.add_argument("--wix", help="手动指定 WiX 工具目录")
    opts = parser.parse_args()

    if not (ROOT / "main.py").is_file():
        raise SystemExit(f"没找到 main.py，当前根目录：{ROOT}")

    kill_running_app()
    for path in (DIST, BUILD):
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)

    hidden = ["--hidden-import=generator", "--hidden-import=builder"]
    # 只用到 QtCore / QtGui / QtWidgets，其余 Qt 模块整块排掉，省几十 MB
    slim_modules = [
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
        "PySide6.QtQuick", "PySide6.QtQuick3D", "PySide6.QtQml", "PySide6.QtQuickWidgets",
        "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput", "PySide6.Qt3DLogic",
        "PySide6.Qt3DAnimation", "PySide6.Qt3DExtras", "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
        "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtDesigner",
        "PySide6.QtTest", "PySide6.QtSql", "PySide6.QtHelp", "PySide6.QtUiTools",
        "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtNetwork",
        "PySide6.QtPositioning", "PySide6.QtBluetooth", "PySide6.QtSerialPort",
        "PySide6.QtSvgWidgets", "PySide6.QtRemoteObjects", "PySide6.QtScxml",
    ]
    excludes: list[str] = []
    if not opts.no_slim:
        for module in slim_modules:
            excludes += ["--exclude-module", module]

    icon_file = Path(opts.icon)
    icon_args: list[str] = []
    if icon_file.is_file():
        icon_args = ["--icon", str(icon_file)]
        print(f"exe 图标：{icon_file}")
    else:
        print("[警告] 未找到 ico，exe 沿用 PyInstaller 默认图标")

    mode = "--onefile" if opts.onefile else "--onedir"
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", mode,
         "--windowed", "--name", APP, *icon_args, *hidden, *excludes, "main.py"])

    app_dir = DIST / APP
    if opts.onefile:
        app_dir.mkdir(parents=True, exist_ok=True)
        exe = DIST / f"{APP}.exe"
        if exe.is_file():
            shutil.move(str(exe), str(app_dir / exe.name))

    # ---- 裁剪用不到的 Qt 二进制 ----
    if not opts.no_slim and not opts.onefile:
        saved = prune_qt(app_dir)
        print(f"已裁剪 Qt 冗余模块，省下 {saved / 1024 / 1024:.1f} MB")

    # ---- 随包 WiX ----
    wix_tools = find_wix_tools(opts.wix)
    if wix_tools:
        target = app_dir / "wix-tools"
        shutil.copytree(wix_tools, target, dirs_exist_ok=True)
        print(f"已内置 WiX：{wix_tools} -> {target}")
        licence = None
        for candidate in list(wix_tools.glob("OSMFEULA.txt")) + \
                list(wix_tools.parent.parent.glob("OSMFEULA.txt")):
            licence = candidate
            break
        if licence:
            shutil.copy2(licence, target / "OSMFEULA.txt")
    else:
        print("[警告] 未找到 WiX 工具链，打包产物将依赖目标机的 wix 命令。")

    # ---- 随包 WiX 扩展（UI / Burn）----
    # 不打包的话，别人的机器上勾「安装向导」会报找不到 WixToolset.UI.wixext：
    # wix 按名字解析扩展时只认 %USERPROFILE%\.wix\extensions 缓存，没有就联网下，
    # 国内机器下不动 nuget.org 时就是这个错。
    if app_dir.is_dir():
        copied = bundle_extensions(app_dir / "wix-tools" / "extensions", wix_tools)
        if copied:
            print(f"已内置 WiX 扩展 {len(copied)} 个：{', '.join(Path(p).stem for p in copied)}")
        else:
            print("[警告] 没找到 WiX 扩展缓存（%USERPROFILE%\\.wix\\extensions），"
                  "勾选安装向导的包在离线机器上会失败。")

    # ---- 声明与许可 ----
    (app_dir / "THIRD-PARTY-NOTICES.txt").write_text(NOTICES, encoding="utf-8")
    for name in ("AI-GENERATED.md", "README.md", "README.en.md", "LICENSE"):
        src = ROOT / name
        if src.is_file():
            shutil.copy2(src, app_dir / name)

    # README 里引用的截图，打包后要能打开
    shot_dir = app_dir / "assets"
    for shot in sorted((ROOT / "assets").glob("screenshot*.png")):
        shot_dir.mkdir(exist_ok=True)
        shutil.copy2(shot, shot_dir / shot.name)

    # 窗口图标：放在 exe 旁边，main.py 的 icon_path() 会找它
    if icon_file.is_file():
        shutil.copy2(icon_file, app_dir / "wix-gui.ico")

    # ---- 自检：跑一次打包后的 exe ----
    exe = app_dir / f"{APP}.exe"
    if exe.is_file():
        print("运行打包产物自检（--selfcheck）…")
        code = subprocess.call([str(exe), "--selfcheck"], cwd=str(app_dir))
        log = app_dir / "output" / "selfcheck.log"
        if log.is_file():
            print(log.read_text(encoding="utf-8", errors="replace"))
        if code != 0:
            print(f"[警告] 自检退出码 {code}，请看上面的日志")

    # ---- 统计体积 ----
    total = sum(f.stat().st_size for f in app_dir.rglob("*") if f.is_file())
    print(f"发行目录：{app_dir}  {total / 1024 / 1024:.1f} MB")

    # ---- 自检产物不进发行包 ----
    out_dir = app_dir / "output"
    if out_dir.is_dir():
        shutil.rmtree(out_dir, ignore_errors=True)
        (app_dir / "output").mkdir()

    if not opts.no_zip:
        zone = DIST / f"{APP}-win64"
        if zone.is_dir():
            shutil.rmtree(zone, ignore_errors=True)
        shutil.make_archive(str(zone), "zip", root_dir=str(DIST), base_dir=APP)
        print(f"压缩包：{zone}.zip")

    return 0


if __name__ == "__main__":
    sys.exit(main())
