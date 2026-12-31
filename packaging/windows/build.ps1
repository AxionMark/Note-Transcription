# 帧记 Windows 桌面版构建（工单 #9）：PyInstaller onedir + Inno Setup。
# 用法（仓库根目录）：
#   powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1
# 想跳过安装包、只出 onedir：加 -SkipInstaller。
# 产物：build\dist\帧记\ 和 build\installer\ 下的安装程序、安装包 ZIP、绿色版 ZIP

[CmdletBinding()]
param(
    [string]$PyInstallerSpec = "pyinstaller>=6.0",
    [string]$InnoSetupPath = "",
    [switch]$SkipInstaller,
    [switch]$Fresh   # 删掉 build 目录重来
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Build = Join-Path $Root "build"
$Dist = Join-Path $Build "dist"
$Work = Join-Path $Build "work"
$Venv = Join-Path $Build "venv-build"
$AppName = "帧记"

function Step([string]$text) { Write-Host "`n==> $text" -ForegroundColor Cyan }

Push-Location $Root
try {
    $version = (Select-String -Path "note_transcription\__init__.py" -Pattern '^__version__ = "(.+)"').Matches[0].Groups[1].Value
    if (-not $version) { throw "读不到版本号" }
    Write-Host "帧记 $version  ($Root)"

    if ($Fresh -and (Test-Path $Build)) {
        Step "清空 build\"
        Remove-Item -Recurse -Force $Build
    }

    Step "准备构建用虚拟环境 $Venv"
    if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
        python -m venv $Venv
    }
    $Py = Join-Path $Venv "Scripts\python.exe"
    & $Py -m pip install --disable-pip-version-check -q --upgrade pip $PyInstallerSpec
    if ($LASTEXITCODE) { throw "装 $PyInstallerSpec 失败" }
    Step "PyInstaller 版本：$((& $Py -m PyInstaller --version))"

    Step "生成多尺寸桌面图标"
    & $Py (Join-Path $PSScriptRoot "icon.py")
    if ($LASTEXITCODE) { throw "生成图标失败" }

    Step "PyInstaller onedir"
    & $Py -m PyInstaller --noconfirm --distpath $Dist --workpath $Work (Join-Path $PSScriptRoot "desktop.spec")
    if ($LASTEXITCODE) { throw "PyInstaller 构建失败" }
    $AppDir = Join-Path $Dist $AppName
    $AppExe = Join-Path $AppDir "$AppName.exe"
    if (-not (Test-Path $AppExe)) { throw "没找到 $AppExe" }

    Step "检查包里没有媒体文件、密钥和测试数据"
    $badNames = "*.mp4", "*.mkv", "*.mov", "*.webm", "*.avi", "*.ts", "*.mpg", "*.flv", "*.wmv",
                "*.m4a", "*.mp3", "*.wav", "*.png", "*.jpg", "*.jpeg", "*.webp",
                ".env", "source.json", "transcript.json", "note.md", "desktop.json",
                "*.pem", "*.key", "*.p12", "credentials*"
    $offenders = @(Get-ChildItem -Recurse -Force -Include $badNames $AppDir -ErrorAction SilentlyContinue)
    # 数据目录和上传缓存是运行时才有的东西，出现在构建产物里就是打包路径写错了。
    $notes = @(Get-ChildItem -Recurse -Force -File $AppDir -Include "*.py", "*.js", "*.json", "*.txt" -ErrorAction SilentlyContinue |
        Select-String -Pattern "sk-[A-Za-z0-9]{16,}", "(NT_ASR_API_KEY|NT_LLM_API_KEY|SILICONFLOW_API_KEY|ANTHROPIC_API_KEY)\s*=\s*[A-Za-z0-9-]{12,}" -ErrorAction SilentlyContinue)
    if ($offenders.Count -or $notes.Count) {
        $offenders | ForEach-Object { Write-Host "  不该在包里：$_" -ForegroundColor Red }
        $notes | ForEach-Object { Write-Host "  可疑内容： $($_.Path):$($_.LineNumber)" -ForegroundColor Red }
        throw "构建产物里混进了媒体 / 密钥 / 测试数据，先修打包路径再出货。"
    }
    $size = (Get-ChildItem -Recurse -File $AppDir | Measure-Object Length -Sum).Sum / 1MB
    Write-Host ("  干净：{0} 个文件，{1:N1} MB" -f (Get-ChildItem -Recurse -File $AppDir).Count, $size)

    if ($SkipInstaller) {
        Step "按 -SkipInstaller 跳过安装包"
        Write-Host "  onedir 目录：$AppDir"
        return
    }

    Step "Inno Setup 编译安装包"
    if (-not $InnoSetupPath) {
        # 逗号在数组字面量里比 + 优先，所以逐条算好再丢进 @()。环境变量可能没设，先滤掉空值。
        $roots = @(${env:ProgramFiles(x86)}, $env:ProgramFiles)
        if ($env:LOCALAPPDATA) { $roots += (Join-Path $env:LOCALAPPDATA "Programs") }
        $candidates = @($roots | Where-Object { $_ } | ForEach-Object { Join-Path $_ "Inno Setup 6\ISCC.exe" })
        $found = Get-Command iscc.exe -ErrorAction SilentlyContinue
        if ($found) { $InnoSetupPath = $found.Source }
        else { $InnoSetupPath = ($candidates | Where-Object { Test-Path $_ } | Select-Object -First 1) }
    }
    if (-not $InnoSetupPath) {
        Write-Warning "没找到 Inno Setup 6，安装包没编译。装一个再来：winget install --id JRSoftware.InnoSetup"
        Write-Host "  onedir 目录已就绪：$AppDir"
        return
    }
    Write-Host "  编译器：$InnoSetupPath"
    $iss = Join-Path $PSScriptRoot "installer.iss"
    & $InnoSetupPath "/DMyAppVersion=$version" "/DDistDir=$AppDir" $iss
    if ($LASTEXITCODE) { throw "ISCC 编译失败" }
    $baseName = Join-Path $Build "installer\$AppName-$version-win64"
    $installer = Get-Item -LiteralPath "$baseName.exe"
    Write-Host ("`n安装包：{0}  ({1:N1} MB)" -f $installer.FullName, ($installer.Length / 1MB))

    Step "压缩安装包和绿色版"
    Compress-Archive -LiteralPath $installer.FullName -DestinationPath "$baseName-安装包.zip" -Force
    Compress-Archive -LiteralPath $AppDir -DestinationPath "$baseName-绿色版.zip" -Force
}
finally {
    Pop-Location
}
