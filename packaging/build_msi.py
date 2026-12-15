# -*- coding: utf-8 -*-
"""用 Python 3.12 的 msilib 把 dist/CowboyTrader 打成 per-user Windows MSI。

必须用带 msilib 的 Python 3.12 运行（Python 3.13 已移除 msilib）：
    C:\\Users\\bruce\\AppData\\Roaming\\Accio\\pre-install\\2186c6e1bbb5\\python\\python.exe packaging\\build_msi.py

产物：dist/CowboyTrader-Setup-<version>-x64.msi
安装位置：%LOCALAPPDATA%\\CowboyTrader（无需管理员权限），并创建开始菜单/桌面快捷方式。
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import msilib
import msilib.schema
import msilib.sequence

ROOT = Path(__file__).resolve().parent.parent
PRODUCT = "COWBOY 操盘手"
MANUFACTURER = "COWBOY"
DESCRIPTION = "COWBOY 操盘手 · A 股模拟交易游戏"
VERSION = "1.0.0"


def build(stage: Path, out: Path) -> None:
    if not stage.is_dir() or not (stage / "CowboyTrader.exe").exists():
        raise SystemExit(f"stage 目录不完整：{stage}（先运行 packaging/build_dist.py）")
    if out.exists():
        out.unlink()
    out.parent.mkdir(parents=True, exist_ok=True)

    print(f"[msi] create database {out}")
    db = msilib.init_database(str(out), msilib.schema, PRODUCT,
                              msilib.gen_uuid(), VERSION, MANUFACTURER)

    # 系统目录：. 表示由 Windows Installer 解析为该标准文件夹
    msilib.add_data(db, "Directory", [
        ("ProgramMenuFolder", "TARGETDIR", "."),
        ("DesktopFolder", "TARGETDIR", "."),
    ])

    cab = msilib.CAB("cab1.cab")
    # 目标：%LOCALAPPDATA%\CowboyTrader（per-user，无需管理员）
    root = msilib.Directory(db, cab, None, str(stage), "TARGETDIR", "SourceDir", 0)
    local = msilib.Directory(db, cab, root, "", "LocalAppDataFolder", ".", 0)
    app = msilib.Directory(db, cab, local, "", "COWBOY", "CowboyTrader", 0)

    feature = msilib.Feature(db, "MainFeature", PRODUCT, DESCRIPTION, 1, 1,
                             None, "COWBOY", 0)
    feature.set_current()

    state = {"dir": 0, "comp": 0, "exe_file": None, "exe_comp": None,
             "files": 0}

    def add_dir(mdir, fs: Path) -> None:
        files = sorted(p for p in fs.iterdir()
                       if p.is_file() and p.suffix.lower() != ".pyc")
        if files:
            state["comp"] += 1
            comp_id = "C%05d" % state["comp"]
            mdir.start_component(component=comp_id, feature=feature,
                                 flags=0, keyfile=files[0].name)
            for f in files:
                fid = mdir.add_file(f.name)
                state["files"] += 1
                if f.name.lower() == "cowboytrader.exe":
                    state["exe_file"] = fid
                    state["exe_comp"] = comp_id
        for child in sorted(p for p in fs.iterdir() if p.is_dir()):
            if child.name in ("__pycache__", "saves"):
                continue
            state["dir"] += 1
            logical = "D%05d" % state["dir"]
            sub = msilib.Directory(db, cab, mdir, child.name, logical,
                                   child.name, 0)
            add_dir(sub, child)

    add_dir(app, stage)
    print(f"[msi] added {state['files']} files in {state['comp']} components")
    if not state["exe_file"]:
        raise SystemExit("未找到 CowboyTrader.exe")
    exe_id = state["exe_file"]
    comp_id = state["exe_comp"]

    # 快捷方式（开始菜单 + 桌面）；目标用 exe 的 File key 引用
    shortcut_rows = []
    for key, folder in (("CowboyStartMenu", "ProgramMenuFolder"),
                        ("CowboyDesktop", "DesktopFolder")):
        shortcut_rows.append((
            key, folder, "COWBOY 操盘手.lnk", comp_id,
            f"[#{exe_id}]", None, DESCRIPTION, None, None, None, 1, "COWBOY",
        ))
    msilib.add_data(db, "Shortcut", shortcut_rows)

    # 标准动作序列（含 CostInitialize / InstallFiles / CreateShortcuts / RegisterProduct / ...）
    for table in ("InstallExecuteSequence", "InstallUISequence",
                  "AdminExecuteSequence", "AdminUISequence",
                  "AdvtExecuteSequence"):
        msilib.add_data(db, table, getattr(msilib.sequence, table))

    print("[msi] build cabinet (this may take a minute) ...")
    started = time.time()
    cab.commit(db)
    db.Commit()
    size_mb = out.stat().st_size / 1024 / 1024
    print(f"[msi] done: {out}  ({size_mb:.1f} MB, {time.time() - started:.1f}s)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", default=str(ROOT / "dist" / "CowboyTrader"))
    parser.add_argument("--out", default=str(
        ROOT / "dist" / f"CowboyTrader-Setup-{VERSION}-x64.msi"))
    args = parser.parse_args()
    build(Path(args.stage), Path(args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
