# -*- coding: utf-8 -*-
"""下载 Windows SDK BuildTools（Microsoft.Windows.SDK.BuildTools NuGet 包）中的
MakeAppx.exe / SignTool.exe / MakePri.exe 到 packaging/tools/sdk（不提交到仓库）。

用法：
    .venv\\Scripts\\python.exe packaging\\fetch_msix_tools.py
"""
from __future__ import annotations

import io
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "packaging" / "tools"
SDK = TOOLS / "sdk"
PKG = "microsoft.windows.sdk.buildtools"
VERSION = "10.0.26100.7705"
JSIGN_VERSION = "7.6"
JSIGN_URL = (f"https://github.com/ebourg/jsign/releases/download/"
             f"{JSIGN_VERSION}/jsign-{JSIGN_VERSION}.jar")
JSIGN = TOOLS / f"jsign-{JSIGN_VERSION}.jar"


def main() -> int:
    TOOLS.mkdir(parents=True, exist_ok=True)
    if not (SDK / "makeappx.exe").exists():
        print(f"下载 BuildTools {VERSION}")
        url = (f"https://api.nuget.org/v3-flatcontainer/{PKG}/{VERSION}/"
               f"{PKG}.{VERSION}.nupkg")
        nupkg = TOOLS / f"{PKG}.{VERSION}.nupkg"
        if not nupkg.exists():
            print(f"  {url}")
            req = urllib.request.Request(url, headers={"User-Agent": "cowboy-msix-tools"})
            with urllib.request.urlopen(req, timeout=300) as r:
                nupkg.write_bytes(r.read())
        print(f"解压 x64 工具到 {SDK}")
        with zipfile.ZipFile(io.BytesIO(nupkg.read_bytes())) as zf:
            for name in zf.namelist():
                parts = name.split("/")
                if len(parts) >= 4 and parts[0] == "bin" and parts[2] == "x64":
                    rel = "/".join(parts[3:])
                    if not rel:
                        continue
                    dest = SDK / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(name) as src, open(dest, "wb") as dst:
                        dst.write(src.read())
    if not JSIGN.exists():
        print(f"下载 Jsign {JSIGN_VERSION}: {JSIGN_URL}")
        req = urllib.request.Request(JSIGN_URL, headers={"User-Agent": "cowboy-msix-tools"})
        with urllib.request.urlopen(req, timeout=300) as r:
            JSIGN.write_bytes(r.read())
    print("完成:", SDK, "|", JSIGN)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
