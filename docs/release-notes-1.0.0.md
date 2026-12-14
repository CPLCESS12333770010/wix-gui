**双击就能用，不用装 Python / Qt / WiX。**

### 能做什么

- **做安装包** —— 文件、快捷方式、注册表、环境变量、文件关联、许可协议、安装向导，全在界面上填，一键出 `.msi`
- **改现成 MSI**（Orca 那种）—— 反解回界面，任意表双击改单元格，另存副本，原文件不动
- **解包 + 打补丁** —— `msiexec /a` 保留目录层级解出文件；生成 `.msp` 增量补丁、`.mst` 变换、多补丁按序号叠加
- **可视化编辑 .wxs** —— 已有 WiX 源码导入、改、再生成

### 下载

| 文件 | 说明 |
| --- | --- |
| `wix-gui-win64.zip` | 成品，解压后双击 `wix-gui.exe`（已内置 Python 3、Qt6、WiX 7.0.1） |
| `wix-gui-src.zip` | 完整源码（GPL-2.0-or-later） |
| `wix-gui-win64.zip.asc` / `SHA256SUMS.txt(.asc)` | GPG 签名与校验值 |

运行环境：Windows 10/11 x64 + .NET Desktop Runtime 8 或更高。不要解压到 `C:\Program Files\` 下。

### 校验

```
gpg --verify SHA256SUMS.txt.asc SHA256SUMS.txt
gpg --verify wix-gui-win64.zip.asc wix-gui-win64.zip
```

签名指纹：`67F74BA38A56D577E02C63B40BD75D356DF5C118`

### 已知边界

- Authenticode 代码签名没有（买不起 OV/EV 证书），所以 SmartScreen 可能提示；完整性靠上面的 GPG + SHA256。
- `.msp` / `.mst` 只在真机安装时生效验证，本机非管理员会话无法端到端验证，已在 README 写明。
- 源码由 AI（豆包）按作者需求生成，作者不主张独立开发，见仓库内 `AI-GENERATED.md`。

本项目与 WiX Toolset 官方无关，非官方第三方工具。
