# mjpilot Windows 启动器（PowerShell）
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$env:PYTHONPATH = (Join-Path $Root 'lib') + ';' + $env:PYTHONPATH
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

$py = $null
foreach ($cand in @('py', 'python', 'python3')) {
    $cmd = Get-Command $cand -ErrorAction SilentlyContinue
    if ($cmd) {
        $ver = & $cmd.Source -c "import sys;print(1 if sys.version_info>=(3,10) else 0)" 2>$null
        if ($ver -eq '1') { $py = $cmd.Source; break }
    }
}
if (-not $py) {
    Write-Host '[错误] 未找到 Python 3.10+，请先安装 https://www.python.org/downloads/windows/' -ForegroundColor Red
    exit 9009
}
& $py -m mjpilot @args
exit $LASTEXITCODE
