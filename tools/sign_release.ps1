# 发布物签名脚本：SHA-256 清单 + GPG 分离签名（可选：OpenSSL 自签 Authenticode）
# 代码由 AI 生成，详见 AI-GENERATED.md
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File tools\sign_release.ps1
#   powershell -ExecutionPolicy Bypass -File tools\sign_release.ps1 -SelfSign
#
# 说明：
#   * GPG 签名给的是"发布者身份 + 完整性"，任何系统都能验，与 Windows 无关；
#   * OpenSSL 自签只能给 exe 做"加密层面"的 Authenticode 签名，
#     Windows 不信任自签根证书，UAC 仍显示"未知发布者"，SmartScreen 仍会拦；
#   * 真正消除 SmartScreen 警告只有 CA 签发的代码签名证书一条路。

param(
    [string]$Dist = (Join-Path $PSScriptRoot "..\dist"),
    [string]$KeyId = "67F74BA38A56D577E02C63B40BD75D356DF5C118",
    [switch]$SelfSign,
    [string]$CertSubject = "CN=wix-gui Self-Signed (NOT FOR PUBLIC RELEASE)",
    [SecureString]$PfxPassword
)

$ErrorActionPreference = "Stop"
$Dist = (Resolve-Path $Dist).Path
$targets = @()

$zip = Join-Path $Dist "wix-gui-win64.zip"
if (Test-Path $zip) { $targets += Get-Item $zip }

$exe = Join-Path $Dist "wix-gui\wix-gui.exe"
if (Test-Path $exe) { $targets += Get-Item $exe }

if (-not $targets) { throw "没找到可签名的文件：$Dist" }

Write-Host "== 1/2 生成 SHA-256 清单 ==" -ForegroundColor Cyan
$sumFile = Join-Path $Dist "SHA256SUMS.txt"
$lines = foreach ($f in $targets) {
    $h = (Get-FileHash -Algorithm SHA256 -Path $f.FullName).Hash.ToLower()
    "{0}  {1}" -f $h, $f.Name
}
$lines | Set-Content -Path $sumFile -Encoding ascii
Get-Content $sumFile | ForEach-Object { Write-Host "  $_" }

Write-Host "`n== 2/2 GPG 分离签名 ==" -ForegroundColor Cyan
$gpg = Get-Command gpg -ErrorAction SilentlyContinue
if (-not $gpg) {
    Write-Host "  未安装 gpg，跳过。装 Gpg4win 后重跑即可。" -ForegroundColor Yellow
} else {
    $keyArgs = @()
    if ($KeyId) { $keyArgs = @("-u", $KeyId) }
    foreach ($f in ($targets + (Get-Item $sumFile))) {
        $asc = "$($f.FullName).asc"
        if (Test-Path $asc) { Remove-Item $asc -Force }
        & gpg --yes --armor --detach-sign @keyArgs --output $asc $f.FullName
        if ($LASTEXITCODE -ne 0) {
            Write-Host "  签名失败（多半是私钥口令需要输入）：$($f.Name)" -ForegroundColor Red
            continue
        }
        Write-Host ("  已签：{0}  ->  {1}" -f $f.Name, (Split-Path $asc -Leaf)) -ForegroundColor Green
    }
    Write-Host "`n  验证方法：gpg --verify SHA256SUMS.txt.asc SHA256SUMS.txt" -ForegroundColor DarkGray
}

if ($SelfSign) {
    Write-Host "`n== 附加：OpenSSL 自签 Authenticode ==" -ForegroundColor Cyan
    $outDir = Join-Path $Dist "selfsign"
    New-Item -ItemType Directory -Force -Path $outDir | Out-Null
    $key = Join-Path $outDir "codesign.key"
    $crt = Join-Path $outDir "codesign.crt"
    $pfx = Join-Path $outDir "codesign.pfx"

    if (-not (Test-Path $crt)) {
        & openssl req -x509 -newkey rsa:4096 -sha256 -days 1825 -nodes `
            -keyout $key -out $crt -subj $CertSubject `
            -addext "extendedKeyUsage=codeSigning" `
            -addext "keyUsage=digitalSignature"
        if ($LASTEXITCODE -ne 0) { throw "openssl 生成证书失败" }
        Write-Host "  已生成自签证书：$crt" -ForegroundColor Green
    }

    if (-not $PfxPassword) {
        $plain = "changeit"
        $PfxPassword = ConvertTo-SecureString $plain -AsPlainText -Force
        Write-Host "  未提供 -PfxPassword，使用默认口令 changeit（仅本地测试）" -ForegroundColor Yellow
    }
    & openssl pkcs12 -export -inkey $key -in $crt -out $pfx -passout pass:changeit -name "wix-gui self-signed"
    Write-Host "  已生成 PFX：$pfx（口令 changeit）" -ForegroundColor Green

    $signtool = (Get-Command signtool -ErrorAction SilentlyContinue)
    if (-not $signtool) {
        Write-Host "  未找到 signtool（需要 Windows SDK），跳过实际签名。" -ForegroundColor Yellow
        Write-Host "  装 SDK 后执行：" -ForegroundColor DarkGray
        Write-Host "    signtool sign /f `"$pfx`" /p changeit /fd sha256 /tr http://timestamp.digicert.com /td sha256 `"$exe`"" -ForegroundColor DarkGray
    } else {
        & signtool sign /f $pfx /p changeit /fd sha256 /tr http://timestamp.digicert.com /td sha256 $exe
        Write-Host "  已签名（自签，Windows 仍会显示未知发布者）" -ForegroundColor Yellow
    }

    Write-Host "`n  查看签名状态：" -ForegroundColor DarkGray
    Get-AuthenticodeSignature -FilePath $exe |
        Select-Object Status, @{ n = 'Signer'; e = { $_.SignerCertificate.Subject } } |
        Format-List
}

Write-Host "`n完成。产物在：$Dist" -ForegroundColor Cyan
