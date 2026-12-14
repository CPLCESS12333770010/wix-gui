# 仓库元数据（给维护者自己看的操作页）

这一页写的是 GitHub 仓库的**描述、topics、发行版**该怎么填，以及为什么这么填。
普通用户不用管这里，去看 [README](../README.md)。

## 1. 仓库描述（About 栏）

GitHub 搜索会把描述当作主要匹配字段，所以描述必须写成**别人会搜的词**，而不是口号。

```
Free open-source MSI editor and WiX GUI: build installers without XML, open/edit/unpack existing .msi, patch (.msp) and transform (.mst). Orca alternative.
```

中文界面上可以补一句在 Website 栏或 README，不需要挤进描述。

## 2. Topics（19 个）

```
msi  msi-editor  msi-installer  wix  wix-toolset  windows-installer
installer  installer-builder  repack  unpack-msi  msp  mst  orca
pyside6  qt6  windows  dotnet  gui
```

topic 页面本身就是流量入口，空着等于自愿消失。

## 3. 一句话原理

- **仓库名**（`wix-gui`）→ 只对知道这个名字的人有效。
- **描述** → 决定 `msi editor`、`msi installer builder` 这类搜索能不能命中。
- **topics** → 决定出现在哪些 topic 列表里（GitHub 的 `topics/msi` 页面有真实访问量）。
- **README 前 10 行** → 决定被搜到、点进来的人会不会真的下载。
- **Releases** → 决定点进来的人能不能立刻上手。没有发行版，前面全部作废。

## 4. 一键写入（推荐）

在 `E:\tc\wix-gui` 下执行，Token 换成自己的（Settings → Developer settings →
Personal access tokens → 勾 `repo` 权限）：

```powershell
# 只改描述和 topics
powershell -ExecutionPolicy Bypass -File tools\github_meta.ps1 -Token ghp_你的token

# 顺带创建 v1.0.0 并上传 zip / 签名 / 校验值 / 源码
powershell -ExecutionPolicy Bypass -File tools\github_meta.ps1 -Token ghp_你的token -Release
```

脚本做的事：`PATCH /repos/{owner}/{repo}` 改描述、`PUT .../topics` 写标签、
`POST .../releases` 建发行版、`POST uploads.github.com/.../assets` 上传附件。
Release 已存在时只补传缺失的附件，重复跑不会报错。

## 5. 手工点也行

1. 仓库首页右侧 **About** 齿轮 → 粘贴上面的描述 → 把 Website 填
   `https://github.com/CPLCESS12333770010/wix-gui/releases`。
2. 同一处 **Topics** 逐个粘贴（19 个，GitHub 上限 20）。
3. **Releases → Draft a new release** → Tag `v1.0.0` → 标题
   `wix-gui 1.0.0 — MSI 编辑器 / WiX 图形界面` → 上传
   `wix-gui-binary` 里的 5 个文件 → Publish。

## 6. 发行版里该带什么

| 文件 | 作用 |
| --- | --- |
| `wix-gui-win64.zip` | 双击即用的成品（已内置 Python/Qt6/WiX） |
| `wix-gui-win64.zip.asc` | GPG 签名，证明包是这个仓库发的 |
| `SHA256SUMS.txt` / `.asc` | 校验值 + 校验值签名 |
| `wix-gui-src.zip` | 完整源码，满足 GPL-2.0-or-later 的分发义务 |

## 7. 别做的事

- 不要为了“看起来厉害”把描述写成 `The best installer ever` —— 搜不到，也没人信。
- 不要只发源码不发成品：这个工具的用户大多不会装 Python。
- 不要承诺 Verified 徽章：GPG 签名和 GitHub 的 Verified 是两套东西，后者需要 GitHub 认的密钥。
