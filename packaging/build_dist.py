# -*- coding: utf-8 -*-
"""组装可独立运行的 COWBOY 操盘手目录（供 MSI 打包）。

用法（在项目根目录用项目 .venv 的 Python 运行）：
    .venv\\Scripts\\python.exe packaging\\build_dist.py

产物：dist/CowboyTrader/
    CowboyTrader.exe      启动器（调用 python\\pythonw.exe app\\MainUI.py）
    python/               便携 Python 运行时 + 精简后的 site-packages
    app/                  游戏源码与历史数据
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
LAUNCHER = ROOT / "packaging" / "launcher.cs"

ROOT_APP_FILES = [
    "MainUI.py", "config.py", "DealMaker.py", "Market.py", "MarketIndex.py",
    "TradingAccount.py", "TradingModel.py", "Tools.py", "original_data.pkl",
]
DATA_PACKAGES = ["pandas", "numpy", "dateutil", "pytz", "tzdata", "shiboken6"]
DATA_LIBS = ["pandas.libs", "numpy.libs"]
PYSIDE_FILES = [
    "__init__.py", "_config.py", "_git_pyside_version.py", "py.typed",
    "QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd",
    "pyside6.abi3.dll", "pyside6.abi3.lib",
    "Qt6Core.dll", "Qt6Gui.dll", "Qt6Widgets.dll", "Qt6DBus.dll",
    "Qt6Network.dll", "Qt6OpenGL.dll", "Qt6Svg.dll",
    "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll",
    "msvcp140_codecvt_ids.dll", "concrt140.dll", "vcruntime140.dll",
    "vcruntime140_1.dll", "opengl32sw.dll",
]
PYSIDE_PLUGINS = ["platforms", "styles", "imageformats", "iconengines",
                  "platforminputcontexts", "networkinformation"]

LIB_IGNORE = shutil.ignore_patterns(
    "__pycache__", "*.pyc", "site-packages", "test", "idlelib", "tkinter",
    "turtledemo", "ensurepip", "venv", "pydoc_data",
)


def copy_tree(src: Path, dst: Path, ignore=None) -> None:
    if not src.exists():
        print(f"  [skip] {src} (missing)")
        return
    shutil.copytree(src, dst, ignore=ignore, dirs_exist_ok=True)


def build(python_home: Path, site_packages: Path, out: Path, csc: Path,
          launcher: Path = LAUNCHER) -> None:
    if out.exists():
        shutil.rmtree(out)
    py_dir = out / "python"
    app_dir = out / "app"
    sp_dir = py_dir / "Lib" / "site-packages"
    sp_dir.mkdir(parents=True, exist_ok=True)

    print("[1/5] Python runtime")
    for name in ("python.exe", "pythonw.exe", "python3.dll",
                 "vcruntime140.dll", "vcruntime140_1.dll"):
        src = python_home / name
        if src.exists():
            shutil.copy2(src, py_dir / name)
        else:
            print(f"  [warn] missing {src}")
    # python3XX.dll：本地是 python313.dll，CI（Python 3.12）是 python312.dll
    for dll in sorted(python_home.glob("python3*.dll")):
        shutil.copy2(dll, py_dir / dll.name)
    copy_tree(python_home / "DLLs", py_dir / "DLLs")
    copy_tree(python_home / "Lib", py_dir / "Lib", ignore=LIB_IGNORE)
    # 确保 Lib/site-packages 存在且只含我们复制的包
    (py_dir / "Lib" / "site-packages").mkdir(parents=True, exist_ok=True)

    print("[2/5] PySide6 (Essentials: QtCore/QtGui/QtWidgets) + shiboken6")
    pyside_dst = sp_dir / "PySide6"
    pyside_dst.mkdir(parents=True, exist_ok=True)
    pyside_src = site_packages / "PySide6"
    for name in PYSIDE_FILES:
        src = pyside_src / name
        if src.exists():
            shutil.copy2(src, pyside_dst / name)
    for name in PYSIDE_PLUGINS:
        copy_tree(pyside_src / "plugins" / name, pyside_dst / "plugins" / name)

    print("[3/5] pandas / numpy / dateutil / pytz / tzdata")
    for name in DATA_PACKAGES:
        src = site_packages / name
        if src.is_dir():
            ignore = shutil.ignore_patterns("tests", "test", "__pycache__", "*.pyc") \
                if name in ("pandas", "numpy") else \
                shutil.ignore_patterns("__pycache__", "*.pyc")
            copy_tree(src, sp_dir / name, ignore=ignore)
        else:
            print(f"  [warn] missing package {src}")
    for name in DATA_LIBS:
        copy_tree(site_packages / name, sp_dir / name)
    # 单文件依赖（dateutil 需要 six）
    for name in ("six.py",):
        src = site_packages / name
        if src.exists():
            shutil.copy2(src, sp_dir / name)

    print("[4/5] app files")
    app_dir.mkdir(parents=True, exist_ok=True)
    for name in ROOT_APP_FILES:
        src = ROOT / "src" / name
        if src.exists():
            shutil.copy2(src, app_dir / name)
    copy_tree(ROOT / "src" / "ui", app_dir / "ui",
              ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    print("[5/5] launcher")
    if not csc.exists():
        print(f"  [warn] csc not found at {csc}; launcher not built")
    else:
        exe = out / "CowboyTrader.exe"
        cmd = [str(csc), "/nologo", "/target:winexe",
               "/r:System.Windows.Forms.dll", f"/out:{exe}", str(launcher)]
        subprocess.run(cmd, check=True)
    total = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    count = sum(1 for p in out.rglob("*") if p.is_file())
    print(f"\nDone: {out}  ({count} files, {total / 1024 / 1024:.1f} MB)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python-home", default=sys.base_prefix)
    parser.add_argument("--site-packages", default=None)
    parser.add_argument("--out", default=str(ROOT / "dist" / "CowboyTrader"))
    parser.add_argument("--csc", default=str(DEFAULT_CSC))
    parser.add_argument("--launcher", default=str(LAUNCHER))
    args = parser.parse_args()
    site_packages = Path(args.site_packages) if args.site_packages else Path(
        [p for p in sys.path if p.endswith("site-packages")][0])
    build(Path(args.python_home), site_packages, Path(args.out), Path(args.csc),
          Path(args.launcher))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
