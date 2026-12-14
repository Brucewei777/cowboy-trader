#requires -Version 5.1
<#
.SYNOPSIS
    为 Cowboy 项目创建独立虚拟环境 `.venv`。

.DESCRIPTION
    优先联网安装 requirements.txt；若当前机器无法访问 PyPI（项目所在机器曾出现该情况），
    则退化为「离线自举」：从同机的另一个 Python 3.13 虚拟环境里拷贝所需包到本项目 .venv。
    离线自举只是本机应急方案，联网后执行
        .venv\Scripts\python.exe -m pip install -r requirements.txt
    即可得到标准环境。

.PARAMETER FallbackSitePackages
    离线自举的来源 site-packages；默认读取环境变量 COWBOY_FALLBACK_SITE_PACKAGES，
    否则使用本机已存在的 VedioGen 虚拟环境。

.PARAMETER Force
    已存在 .venv 时也重建。
#>
param(
    [string]$FallbackSitePackages = "",
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$venvDir = Join-Path $root '.venv'
$venvPython = Join-Path $venvDir 'Scripts\python.exe'

if ((Test-Path $venvPython) -and -not $Force) {
    & $venvPython -c "import PySide6, matplotlib, mplfinance, pandas, numpy, scipy" 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[bootstrap] .venv 已存在且依赖完整：$venvPython"
        exit 0
    }
    Write-Host "[bootstrap] .venv 已存在但依赖不完整，继续补装。"
}

# ---------- 1. 创建 venv ----------
if (-not (Test-Path $venvPython)) {
    Write-Host "[bootstrap] 创建虚拟环境：$venvDir"
    $basePython = (Get-Command python -ErrorAction SilentlyContinue)
    if (-not $basePython) {
        throw "找不到 python，请先安装 Python 3.13 并加入 PATH。"
    }
    & python -m venv $venvDir
    if ($LASTEXITCODE -ne 0) { throw "创建虚拟环境失败（python -m venv）。" }
}

& $venvPython -m pip install --upgrade pip --quiet --disable-pip-version-check --timeout 10 --retries 0 2>$null | Out-Null

# ---------- 2. 优先联网安装 ----------
$req = Join-Path $root 'requirements.txt'
Write-Host "[bootstrap] 尝试联网安装依赖（失败则自动离线自举）..."
& $venvPython -m pip install --disable-pip-version-check --timeout 10 --retries 0 -r $req 2>&1 | Out-Null
$pipOk = ($LASTEXITCODE -eq 0)
$importOk = $false
if ($pipOk) {
    & $venvPython -c "import PySide6, matplotlib, mplfinance, pandas, numpy, scipy" 2>&1 | Out-Null
    $importOk = ($LASTEXITCODE -eq 0)
}
$onlineOk = ($pipOk -and $importOk)

if (-not $onlineOk) {
    Write-Warning "[bootstrap] 联网安装失败，切换到离线自举模式。"
    if (-not $FallbackSitePackages) {
        $FallbackSitePackages = $env:COWBOY_FALLBACK_SITE_PACKAGES
    }
    if (-not $FallbackSitePackages) {
        $FallbackSitePackages = Join-Path $env:USERPROFILE 'IdeaProjects\VedioGen\modules\.venv\Lib\site-packages'
    }
    if (-not (Test-Path $FallbackSitePackages)) {
        throw "找不到离线依赖来源：$FallbackSitePackages。请联网后执行 pip install -r requirements.txt。"
    }
    Write-Host "[bootstrap] 离线依赖来源：$FallbackSitePackages"

    $target = Join-Path $venvDir 'Lib\site-packages'
    New-Item -ItemType Directory -Force -Path $target | Out-Null

    # 运行必需 + 测试所需的包（及其 dist-info）
    $packages = @(
        'PySide6', 'shiboken6', 'matplotlib', 'mplfinance', 'pandas', 'numpy', 'scipy',
        'PIL', 'dateutil', 'pytz', 'tzdata', 'packaging', 'cycler', 'kiwisolver',
        'pyparsing', 'fontTools', 'contourpy',
        'pytest', '_pytest', 'pluggy', 'iniconfig', 'colorama', 'pygments',
        'numpy.libs', 'pandas.libs', 'scipy.libs'
    )
    $distInfoPatterns = @(
        'pyside6*', 'shiboken6*', 'matplotlib*', 'mplfinance*', 'pandas*', 'numpy*', 'scipy*',
        'pillow*', 'python_dateutil*', 'pytz*', 'tzdata*', 'packaging*', 'cycler*',
        'kiwisolver*', 'pyparsing*', 'fonttools*', 'contourpy*',
        'pytest*', 'pluggy*', 'iniconfig*', 'colorama*', 'pygments*'
    )

    $robocopy = { param($src, $dst) 
        robocopy $src $dst /E /NFL /NDL /NJH /NJS /NP /R:1 /W:1 | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "robocopy 失败：$src -> $dst (exit $LASTEXITCODE)" }
    }

    foreach ($p in $packages) {
        $src = Join-Path $FallbackSitePackages $p
        if (Test-Path $src) {
            Write-Host "  copy $p"
            & $robocopy $src (Join-Path $target $p)
        }
    }
    foreach ($pat in $distInfoPatterns) {
        Get-ChildItem $FallbackSitePackages -Directory -Filter $pat -ErrorAction SilentlyContinue | ForEach-Object {
            & $robocopy $_.FullName (Join-Path $target $_.Name)
        }
    }
    # 单文件模块
    foreach ($f in @('six.py')) {
        $src = Join-Path $FallbackSitePackages $f
        if (Test-Path $src) { Copy-Item $src (Join-Path $target $f) -Force }
    }
}

# ---------- 3. 验证 ----------
Write-Host "[bootstrap] 验证依赖……"
& $venvPython -c "import sys, PySide6, matplotlib, mplfinance, pandas, numpy, scipy, pytest; print('python', sys.version.split()[0]); print('PySide6', PySide6.__version__); print('matplotlib', matplotlib.__version__); print('pandas', pandas.__version__); print('numpy', numpy.__version__); print('scipy', scipy.__version__); print('pytest', pytest.__version__)"
if ($LASTEXITCODE -ne 0) { throw "依赖验证失败，请联网后执行 pip install -r requirements.txt。" }
Write-Host "[bootstrap] 完成：$venvPython"
