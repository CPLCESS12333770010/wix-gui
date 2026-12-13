# 关于本项目的生成方式声明 / AI-Generated Disclosure

**声明日期：2026-12-12**

## 中文声明

本项目（`wix-gui`，即 WiX Toolset 的 Qt6 图形界面工装）的源代码**由 AI（豆包）根据本人的需求描述逐步生成**，
**并非本人独立编写**。

具体来说：

- `main.py`、`generator.py`、`builder.py`、`selftest.py`、`ui_selftest.py`、
  `CMakeLists.txt`、`run.bat`、`tools/gen_guid.pl` 及本文档，均为 AI 生成内容；
- 本人提供的部分为：需求描述、目标技术栈指定（Qt6 / Python / CMake / Ninja / Perl / WiX）、
  运行环境、测试反馈与验收意见；
- 代码的调试修正、报错排查（WiX 7 的 `--acceptEula` 变更、CMake 抓错 Python 解释器、
  Qt 控件初始化顺序等）同样由 AI 完成。

因此，**本人不对本项目主张"完全原创"或"独立开发"**。任何引用、分发或展示本项目时，
不应表述为本人独立编写。

## English Disclosure

The source code of this project (`wix-gui`, a Qt6 GUI wrapper for the WiX Toolset) was
**generated step by step by an AI assistant (Doubao) from the author's requirements**,
and was **not written independently by the author**.

The author's contribution is limited to: the requirement description, the choice of
technology stack (Qt6 / Python / CMake / Ninja / Perl / WiX), the runtime environment,
and test feedback. All source files, build scripts, and this document were produced by AI.

The author therefore **does not claim original authorship or independent development**
of this code, and it should not be presented as such.

## 第三方组件 / Third-party components

本项目**不包含**下列组件的源码，仅通过接口调用：

| 组件 | 许可证 | 说明 |
| --- | --- | --- |
| PySide6 / Qt 6 | LGPL-3.0 | 以 `import` 方式调用；若打包成 exe 分发，需遵守 LGPL 的替换与声明义务 |
| WiX Toolset | MS-RL | 仅以命令行子进程方式调用（`wix build` / `candle` + `light`），不构成衍生作品 |
| Python | PSF License | 运行时 |

## 商标与非官方声明 / Trademark notice

**本项目与 WiX Toolset 官方（Microsoft Corporation / .NET Foundation）无关。**

- 本工具是由第三方（个人）开发的独立图形界面，**未经 Microsoft Corporation 或
  .NET Foundation 授权、认可、赞助或背书**，不是官方产品，也不代表官方立场；
- "WiX"、"WiX Toolset" 为其各自权利人的商标，本项目仅在**说明兼容对象**这一描述性
  意义上使用该名称，不用于指示商品或服务的来源；
- 项目名中的 "GUI" 与本文档中的表述均明确表明这是独立第三方外壳工具；
- 如权利人认为本项目命名或表述构成不当使用，请联系作者，将及时调整。

This project is **not affiliated with, authorized, endorsed, or sponsored by
Microsoft Corporation or the .NET Foundation**. "WiX" and "WiX Toolset" are trademarks
of their respective owners and are used here only in a descriptive sense to state
compatibility with that toolchain.

## 免责

代码按"现状"提供，不附带任何担保。使用本项目生成的安装包、造成的系统变更或数据影响，
由使用者自行承担。
