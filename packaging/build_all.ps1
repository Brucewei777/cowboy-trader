$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$venvPy = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    throw "未找到 .venv，请先运行 scripts\bootstrap_venv.ps1 或创建虚拟环境并安装 requirements.txt"
}

Write-Host "== 1/2 组装便携运行目录 dist\CowboyTrader =="
& $venvPy "packaging\build_dist.py"
if ($LASTEXITCODE -ne 0) { throw "build_dist.py 失败" }

Write-Host "== 2/2 生成 MSI（使用 Python 3.12 的 msilib）=="
& py -3.12 "packaging\build_msi.py"
if ($LASTEXITCODE -ne 0) { throw "build_msi.py 失败（需要可用的 Python 3.12：py -3.12）" }

Write-Host "完成：dist\CowboyTrader-Setup-1.0.0-x64.msi"
