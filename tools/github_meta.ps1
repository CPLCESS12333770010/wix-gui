# 本文件由 AI（豆包）根据本人需求生成，非本人独立编写。声明见 AI-GENERATED.md。
<#
.SYNOPSIS
  用 GitHub REST API 设置仓库描述 / topics，并（可选）创建 Release 上传产物。
.PARAMETER Token
  具有 repo 权限的 Personal Access Token（classic 或 fine-grained 均可）。
.PARAMETER Release
  加上这个开关才顺带创建 v1.0.0 发行版并上传 wix-gui-binary 里的文件。
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File tools\github_meta.ps1 -Token ghp_xxx -Release
#>
param(
    [Parameter(Mandatory = $true)][string]$Token,
    [string]$Owner = "CPLCESS12333770010",
    [string]$Repo = "wix-gui",
    [switch]$Release,
    [string]$Tag = "v1.0.0",
    [string]$BinDir = "E:\tc\wix-gui-binary"
)

$ErrorActionPreference = "Stop"
$api = "https://api.github.com/repos/$Owner/$Repo"
$headers = @{
    Authorization          = "Bearer $Token"
    Accept                 = "application/vnd.github+json"
    "X-GitHub-Api-Version" = "2022-11-28"
    "User-Agent"           = "wix-gui-release-script"
}

$description = "Free open-source MSI editor and WiX GUI: build installers without XML, open/edit/unpack existing .msi, patch (.msp) and transform (.mst). Orca alternative."
$topics = @(
    "msi", "msi-editor", "msi-installer", "wix", "wix-toolset", "windows-installer",
    "installer", "installer-builder", "repack", "unpack-msi", "msp", "mst", "orca",
    "pyside6", "qt6", "windows", "dotnet", "gui"
)

function Invoke-GitHub {
    param([string]$Method, [string]$Uri, $Body, [string]$ContentType = "application/json")
    $params = @{ Method = $Method; Uri = $Uri; Headers = $headers; ErrorAction = "Stop" }
    if ($null -ne $Body) {
        $params.Body = $Body
        $params.ContentType = $ContentType
    }
    return Invoke-RestMethod @params
}

Write-Host "[1/3] 设置仓库描述与主页…"
$patch = @{ description = $description; homepage = "https://github.com/$Owner/$Repo/releases"; has_issues = $true } |
    ConvertTo-Json -Compress
$null = Invoke-GitHub -Method PATCH -Uri $api -Body $patch
Write-Host "      描述已更新"

Write-Host "[2/3] 设置 topics…"
$topicBody = @{ names = $topics } | ConvertTo-Json -Compress
$null = Invoke-GitHub -Method PUT -Uri "$api/topics" -Body $topicBody
Write-Host ("      已写入 {0} 个 topic：{1}" -f $topics.Count, ($topics -join ", "))

if (-not $Release) {
    Write-Host "完成（未创建 Release，加 -Release 才做）。"
    return
}

Write-Host "[3/3] 创建 Release $Tag …"
$assets = @(
    "wix-gui-win64.zip",
    "wix-gui-win64.zip.asc",
    "SHA256SUMS.txt",
    "SHA256SUMS.txt.asc",
    "wix-gui-src.zip"
)

$existing = $null
try { $existing = Invoke-GitHub -Method GET -Uri "$api/releases/tags/$Tag" } catch { $existing = $null }

if ($existing) {
    Write-Host "      Release $Tag 已存在，只补传缺失的附件"
    $releaseId = $existing.id
    $have = @($existing.assets | ForEach-Object { $_.name })
}
else {
    $body = @{
        tag_name         = $Tag
        target_commitish = "main"
        name             = "wix-gui 1.0.0 — MSI 编辑器 / WiX 图形界面"
        draft            = $false
        prerelease       = $false
        generate_release_notes = $false
    } | ConvertTo-Json -Compress
    $rel = Invoke-GitHub -Method POST -Uri "$api/releases" -Body $body
    $releaseId = $rel.id
    $have = @()
    Write-Host "      Release 已创建：$($rel.html_url)"
}

foreach ($name in $assets) {
    if ($have -contains $name) { Write-Host "      跳过 $name（已存在）"; continue }
    $path = Join-Path $BinDir $name
    if (-not (Test-Path -LiteralPath $path)) { Write-Host "      [警告] 缺文件 $path"; continue }
    $bytes = [System.IO.File]::ReadAllBytes($path)
    $ctype = if ($name -like "*.zip") { "application/zip" } else { "text/plain" }
    $uri = "https://uploads.github.com/repos/$Owner/$Repo/releases/$releaseId/assets?name=$name"
    $null = Invoke-RestMethod -Method POST -Uri $uri -Headers $headers -Body $bytes `
        -ContentType $ctype -TimeoutSec 600
    Write-Host ("      已上传 {0}（{1:N0} 字节）" -f $name, $bytes.Length)
}

Write-Host "完成：https://github.com/$Owner/$Repo/releases/tag/$Tag"
