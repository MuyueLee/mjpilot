# mjpilot 客户端安装（Windows）
#   装到 %LOCALAPPDATA%\mjpilot，加入用户 PATH，创建桌面与开始菜单快捷方式
param(
  [string]$Prefix = (Join-Path $env:LOCALAPPDATA 'mjpilot'),
  [switch]$NoPath,
  [switch]$NoShortcut
)
$ErrorActionPreference = 'Stop'
$Src = Split-Path -Parent $MyInvocation.MyCommand.Path

$py = $null
foreach ($cand in @('py', 'python', 'python3')) {
    $cmd = Get-Command $cand -ErrorAction SilentlyContinue
    if ($cmd) {
        $ver = & $cmd.Source -c "import sys;print(1 if sys.version_info>=(3,10) else 0)" 2>$null
        if ($ver -eq '1') { $py = $cmd.Source; break }
    }
}
if (-not $py) {
    throw '需要 Python 3.10+。请先安装 https://www.python.org/downloads/windows/ 并勾选 Add to PATH。'
}

Write-Host "安装到 $Prefix"
New-Item -ItemType Directory -Force -Path (Join-Path $Prefix 'lib'), (Join-Path $Prefix 'bin') | Out-Null
$lib = Join-Path $Prefix 'lib\mjpilot'
if (Test-Path $lib) { Remove-Item -Recurse -Force $lib }
Copy-Item -Recurse (Join-Path $Src 'mjpilot') $lib
Get-ChildItem -Recurse -Directory (Join-Path $Prefix 'lib') -Filter '__pycache__' -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

# 安装后的启动器：PYTHONPATH 指向 $Prefix/lib
$batInstalled = @"
@echo off
setlocal
set "PYTHONPATH=$Prefix\lib;%PYTHONPATH%"
chcp 65001 >nul 2>&1
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "MJ_AUTOLOG=--auto-log="
if /I "%~1"=="serve" set "MJ_AUTOLOG="
where py >nul 2>&1 && (py -3 -c "import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && (py -3 -m mjpilot %MJ_AUTOLOG% %* & exit /b %errorlevel%))
python -c "import sys;sys.exit(0 if sys.version_info>=(3,10) else 1)" >nul 2>&1 && (python -m mjpilot %MJ_AUTOLOG% %* & exit /b %errorlevel%))
echo [ERROR] Python 3.10+ not found. See README.txt.
exit /b 9009
"@
Set-Content -Path (Join-Path $Prefix 'bin\mjpilot.bat') -Value $batInstalled -Encoding ASCII

$bin = Join-Path $Prefix 'bin'
if (-not $NoPath) {
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if ($userPath -notlike "*$bin*") {
        [Environment]::SetEnvironmentVariable('Path', "$userPath;$bin", 'User')
        Write-Host "已把 $bin 加入用户 PATH（新开终端生效）"
    }
}

if (-not $NoShortcut) {
    try {
        $ws = New-Object -ComObject WScript.Shell
        foreach ($dir in @([Environment]::GetFolderPath('Desktop'),
                           (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))) {
            if (-not (Test-Path $dir)) { continue }
            $lnk = $ws.CreateShortcut((Join-Path $dir 'mjpilot 四川麻将.lnk'))
            $lnk.TargetPath = (Join-Path $bin 'mjpilot.bat')
            $lnk.WorkingDirectory = $Prefix
            $lnk.Description = '命令行四川麻将'
            $lnk.Save()
        }
        Write-Host '已创建桌面与开始菜单快捷方式'
    } catch {
        Write-Host "快捷方式创建失败（可忽略）：$_"
    }
}

& (Join-Path $bin 'mjpilot.bat') --help | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Host '自检通过：mjpilot 可用' } else { Write-Host '自检失败，请检查 Python 环境' }
