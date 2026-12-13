# 把 wix-gui 上传到 GitHub（从零到可下载 Release）

> 适用环境：本机 Windows + git 2.56.1（已装），项目在 `E:\tc\wix-gui`。
> 本机没装 `gh`（GitHub 命令行），本教程全部用 git + 网页完成，不需要额外安装任何东西。

## 当前已经做完的事

```
E:\tc\wix-gui\.git          已初始化，默认分支 main，还没有任何 commit
E:\tc\wix-gui\.gitignore    已配好：dist/ build/ output/ __pycache__/ *.pfx *.p12 *.key *.log 全部排除
E:\tc\wix-gui\.gitattributes 已配好：统一换行符，二进制文件标记 binary
已暂存 29 个文件，合计 1.25 MB
```

排除掉的东西（**重要**）：`dist\` 149.5 MB 里含 PySide6 运行时和 WiX 7.0.1 工具，`dist\selfsign\` 里还有私钥和口令为 `123456` 的 pfx——这些**绝对不能进仓库**，已经在忽略规则里了。发行包走后面的 Release 上传。

---

## 第 1 步：填提交身份（两条命令，一次就好）

GitHub 上的每次提交都会显示作者名和邮箱，必须和你的 GitHub 账号对应，否则 GitHub 不会把提交算到你名下。

```powershell
cd E:\tc\wix-gui
git config --global user.name  "你的GitHub用户名"
git config --global user.email "你的GitHub邮箱"
```

确认：

```powershell
git config --global user.name
git config --global user.email
```

> 隐私提示：不想公开真实邮箱，去 GitHub → Settings → Emails 勾上 "Keep my email addresses private"，它会给你一个 `12345678+用户名@users.noreply.github.com` 形式的地址，用它就行。

## 第 2 步：网页上建一个空仓库

1. 打开 https://github.com/new
2. **Repository name** 填 `wix-gui`
3. 可见性选 **Public**（想先私密选 Private，之后能改）
4. **下面三个勾全部不要勾**：Add a README file / Add .gitignore / Choose a license
   —— 勾了会生成一个 commit，你本地第一次 push 就会冲突，得多做一步合并。
5. 点 **Create repository**，停在跳出来的 "…or push an existing repository" 页面。

## 第 3 步：提交并推送

```powershell
cd E:\tc\wix-gui
git commit -m "初始提交：WiX GUI 打包工具（PySide6）"
git remote add origin https://github.com/你的用户名/wix-gui.git
git branch -M main
git push -u origin main
```

`push` 时会要求认证，**这里最容易卡住**：GitHub 从 2021 年起不接受账号密码，输入密码一定失败。二选一：

### 方案 A：SSH 密钥（推荐，配一次以后永久免密）

```powershell
# 1) 生成密钥（邮箱换成你的；一路回车，口令可留空）
ssh-keygen -t ed25519 -C "你的GitHub邮箱"

# 2) 复制公钥全文（.pub 结尾那个文件，不是不带后缀的私钥）
Get-Content "$env:USERPROFILE\.ssh\id_ed25519.pub" | Set-Clipboard

# 3) 浏览器打开 https://github.com/settings/keys → New SSH key
#    Title 随便填（如 home-pc），Key 粘贴刚才复制的整行 → Add SSH key

# 4) 验证（第一次会问 yes/no，输 yes）
ssh -T git@github.com
# 出现 "Hi 用户名! You've successfully authenticated" 就成功

# 5) 把 remote 从 https 换成 ssh
cd E:\tc\wix-gui
git remote set-url origin git@github.com:你的用户名/wix-gui.git
git push -u origin main
```

### 方案 B：HTTPS + 个人访问令牌（PAT）

1. 打开 https://github.com/settings/tokens → **Generate new token (classic)**
2. Note 填 `wix-gui-push`，Expiration 选 90 天，Scopes 勾 **repo**
3. 生成后立刻复制（只显示一次，形如 `ghp_xxxxxxxx`）
4. `git push` 提示 Password 时，粘贴这个令牌（不是账号密码），Username 填你的 GitHub 用户名

> 令牌等同密码，别写进任何文件、别提交、别截图发出去。泄露了立刻在上面页面 Revoke。

推送成功后刷新仓库页面，应该能看到 `main.py`、`generator.py`、`README.md`、`AI-GENERATED.md`、`assets\wix-gui.ico` 等 29 个文件。

---

## 第 4 步：把发行包放到 Release（不是放进仓库）

仓库里不放 43 MB 的 zip，GitHub 单文件硬上限 100 MB，超过 50 MB 会警告，长期这么搞仓库会变成几百 MB 没法 clone。

1. 仓库页右侧 → **Releases** → **Create a new release**
2. **Choose a tag** 输入 `v1.0.0` → 点 "Create new tag"
3. Title 填 `wix-gui v1.0.0`
4. Description 里至少写清：需要 .NET Runtime 8+、exe 没有 Authenticode 签名、首次运行有 SmartScreen 提示、校验方法见下
5. **Attach binaries** 上传这三个（都在 `E:\tc\wix-gui\dist\`）：

```
wix-gui-win64.zip          43,459,187 字节
wix-gui-win64.zip.asc        273 字节
SHA256SUMS.txt               164 字节
```

6. 点 **Publish release**

Release 附件单文件上限 2 GB，比仓库宽松得多，这才是分发二进制的地方。

## 第 5 步：README 里补上校验方法（可选但建议）

用户下载后这样验证，你在 README 里加一段：

```powershell
gpg --import wix-gui-pubkey.asc        # 从仓库 assets\ 下载
gpg --verify wix-gui-win64.zip.asc wix-gui-win64.zip
# 期望：Good signature from "wix-gui releases <...>"
# 密钥指纹：67F74BA38A56D577E02C63B40BD75D356DF5C118
```

---

## 可选：两件值得补的事

### 1. 加一个 LICENSE 文件

现在仓库没有许可证，法律上等于"保留所有权利"，别人连 fork 都不敢。建议 MIT（最省事）：

```powershell
cd E:\tc\wix-gui
# 用 GitHub 网页 Add file → Create new file → 文件名输入 LICENSE → 选模板 MIT 最稳
```

不管选哪个，记得在 README 写清：**你打包进 `dist\` 的 PySide6 是 LGPL-3.0、WiX 是 MS-RL，它们不因你的 MIT 而改变**（这条你 README 里已经有了）。

### 2. 让提交显示 "Verified"（用你已有的 GPG 密钥）

你本机已经有 `67F74BA38A56D577E02C63B40BD75D356DF5C118`（无口令 ed25519）：

```powershell
cd E:\tc\wix-gui
git config --global user.signingkey 67F74BA38A56D577E02C63B40BD75D356DF5C118
git config --global commit.gpgsign true
# 把公钥传到 GitHub：https://github.com/settings/keys → New GPG key
Get-Content E:\tc\wix-gui\assets\wix-gui-pubkey.asc | Set-Clipboard
```

之后每次 `git commit` 自动签名，GitHub 提交记录上会出现绿色 Verified。

> 注意：GPG 验签只能证明"这个 commit 是你签的"，**和 exe 的 Authenticode 完全是两套体系**，别混为一谈。

---

## 常见报错对照

| 报错 | 原因 | 处理 |
|---|---|---|
| `remote: Support for password authentication was removed` | 用了账号密码 | 改 SSH（方案 A）或 PAT（方案 B） |
| `failed to push some refs ... non-fast-forward` | 网页建仓库时勾了 README | `git pull --rebase origin main` 再 `push` |
| `Permission denied (publickey)` | SSH 公钥没加到 GitHub，或用了 `id_ed25519`（私钥） | 重新复制 `.pub` 内容 |
| `file is 43 MB; this exceeds GitHub's file size limit of 100 MB` | 把 zip 提交进了仓库 | `git rm --cached dist\*.zip`，走 Release |
| `LF will be replaced by CRLF` | Windows 换行符自动转换 | 无害，已用 `.gitattributes` 统一，忽略即可 |
| `src refspec main does not match any` | 还没 commit | 先 `git commit` |
| 提示 `dubious ownership` | 仓库属主与当前用户不一致 | `git config --global --add safe.directory E:/tc/wix-gui` |

## 以后每次改完代码的标准流程

```powershell
cd E:\tc\wix-gui
git status                 # 看改了什么
git add -A
git commit -m "说明这次改了什么"
git push
```

想发新版：改 `README.md` 里的版本号 → 重新 `python tools\make_dist.py` → `tools\sign_release.ps1` → 网页 New release 传新 zip。
