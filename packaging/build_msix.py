# -*- coding: utf-8 -*-
"""模仿 Visual Studio「Create App Packages」生成 MSIX + .msixupload。

产物（dist/）：
  CowboyTrader_1.0.0.0_x64.msix           未签名（放入 .msixupload，供 Microsoft Store 提交）
  CowboyTrader_1.0.0.0_x64_signed.msix    用本机自签名测试证书签名（供旁加载测试）
  CowboyTrader_1.0.0.0_x64.msixupload     ZIP 容器：未签名 .msix（VS 的 Store 上传包格式）
  CowboyTraderDev.cer                     自签名测试证书公钥（需信任后才能旁加载）

依赖：
  - .venv（PySide6/pandas/numpy + Pillow）：组装 dist/CowboyTraderMsix
  - MakeAppx.exe：packaging/tools/sdk（可运行 packaging/fetch_msix_tools.py 获取）
  - Jsign（jsign-*.jar，需要 Java）：给旁加载副本签名（本机 SignTool 无法识别 APPX/MSIX，故用 Jsign）
  - Windows PowerShell 的 New-SelfSignedCertificate（生成本机测试证书）

用法：
    .venv\\Scripts\\python.exe packaging\\build_msix.py
    .venv\\Scripts\\python.exe packaging\\build_msix.py --skip-dist
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
PACKAGING = ROOT / "packaging"

# ---- MSIX 身份（与 Partner Center「产品管理 → 产品标识」一致）----
IDENTITY_NAME = "BruceWei.4054CF738D09"
PUBLISHER = "CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610"
PUBLISHER_DISPLAY = "Bruce Wei"
# 必须是 Partner Center 里已保留的应用显示名称
DISPLAY_NAME = "新操盘手"
DESCRIPTION = "新操盘手 · A 股模拟交易游戏"
MSIX_VERSION = "1.0.0.0"
MSIX_BASENAME = f"CowboyTrader_{MSIX_VERSION}_x64"

FONTS = [
    Path(r"C:\Windows\Fonts\msyhbd.ttc"),
    Path(r"C:\Windows\Fonts\msyh.ttc"),
    Path(r"C:\Windows\Fonts\arialbd.ttf"),
]
BG = (13, 20, 32)
BG2 = (20, 30, 46)
RED = (255, 77, 94)
GREEN = (31, 209, 139)
GOLD = (245, 197, 66)
TEXT = (236, 241, 248)
MUTED = (150, 163, 181)


def font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONTS:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue
    return ImageFont.load_default()


def draw_background(draw: ImageDraw.ImageDraw, w: int, h: int) -> None:
    draw.rectangle([0, 0, w, h], fill=BG)
    for x in range(0, w, max(1, w // 24)):
        draw.line([(x, 0), (x, h)], fill=(18, 27, 41), width=max(1, w // 700))
    for y in range(0, h, max(1, h // 24)):
        draw.line([(0, y), (w, y)], fill=(18, 27, 41), width=max(1, w // 700))


def draw_candles(draw: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int) -> None:
    """在 (x0,y0,w,h) 里画 5 根红绿蜡烛 + 金色均价线。"""
    import random
    rnd = random.Random(7)
    n = 5
    step = w / n
    body_w = max(6, int(step * 0.45))
    points = []
    prices = [0.42, 0.35, 0.52, 0.46, 0.20]
    for i in range(n):
        cx = int(x0 + step * (i + 0.5))
        close = y0 + int(h * prices[i])
        open_ = y0 + int(h * (prices[i] + rnd.uniform(-0.09, 0.09) + 0.03))
        top, bottom = min(open_, close), max(open_, close)
        color = RED if close < open_ else GREEN
        wick = int(h * 0.06)
        draw.line([(cx, max(y0, top - wick)), (cx, min(y0 + h, bottom + wick))],
                  fill=color, width=max(2, w // 80))
        draw.rounded_rectangle([cx - body_w // 2, top, cx + body_w // 2, max(top + 2, bottom)],
                               radius=max(1, body_w // 6), fill=color)
        points.append((cx, close))
    draw.line(points, fill=GOLD, width=max(2, w // 90), joint="curve")


def make_square_master() -> Image.Image:
    img = Image.new("RGB", (1024, 1024), BG)
    d = ImageDraw.Draw(img)
    draw_background(d, 1024, 1024)
    # 右侧蜡烛图
    draw_candles(d, 520, 250, 430, 500)
    # 左侧大 C
    d.text((110, 245), "C", font=font(560), fill=TEXT)
    d.rectangle([126, 850, 470, 870], fill=RED)
    d.text((130, 885), "COWBOY", font=font(58), fill=MUTED)
    return img


def make_wide_master() -> Image.Image:
    img = Image.new("RGB", (1024, 496), BG)
    d = ImageDraw.Draw(img)
    draw_background(d, 1024, 496)
    d.text((70, 84), "C", font=font(300), fill=TEXT)
    d.rectangle([90, 386, 330, 400], fill=RED)
    d.text((390, 150), "COWBOY", font=font(104), fill=TEXT)
    d.text((390, 280), "操盘手", font=font(100), fill=GOLD)
    return img


def make_splash_master() -> Image.Image:
    img = Image.new("RGB", (1240, 600), BG)
    d = ImageDraw.Draw(img)
    draw_background(d, 1240, 600)
    d.text((120, 100), "C", font=font(360), fill=TEXT)
    d.text((560, 175), "COWBOY", font=font(128), fill=TEXT)
    d.text((560, 330), "操盘手", font=font(118), fill=GOLD)
    d.rectangle([570, 480, 900, 494], fill=RED)
    return img


def write_assets(assets: Path) -> None:
    assets.mkdir(parents=True, exist_ok=True)
    square = make_square_master()
    wide = make_wide_master()
    splash = make_splash_master()

    def save_square(name: str, size: int) -> None:
        square.resize((size, size), Image.LANCZOS).save(assets / name)

    save_square("Square150x150Logo.png", 150)
    save_square("Square44x44Logo.png", 44)
    save_square("StoreLogo.png", 50)
    save_square("Square310x310Logo.png", 310)
    save_square("SmallTile.png", 71)
    wide.resize((310, 150), Image.LANCZOS).save(assets / "Wide310x150Logo.png")
    splash.resize((620, 300), Image.LANCZOS).save(assets / "SplashScreen.png")


def build_manifest(identity: str, publisher: str, publisher_display: str,
                   display_name: str) -> str:
    def attr(value: str) -> str:
        return value.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;")

    return f'''<?xml version="1.0" encoding="utf-8"?>
<Package
    xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
    xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
    xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
    IgnorableNamespaces="uap rescap">
  <Identity Name="{attr(identity)}" Publisher="{attr(publisher)}" Version="{MSIX_VERSION}" ProcessorArchitecture="x64" />
  <Properties>
    <DisplayName>{attr(display_name)}</DisplayName>
    <PublisherDisplayName>{attr(publisher_display)}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="10.0.17763.0" MaxVersionTested="10.0.22621.0" />
  </Dependencies>
  <Resources>
    <Resource Language="zh-CN" />
    <Resource Language="en-US" />
  </Resources>
  <Applications>
    <Application Id="App" Executable="CowboyTrader.exe" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="{attr(display_name)}" Description="{attr(DESCRIPTION)}"
          BackgroundColor="transparent"
          Square150x150Logo="Assets\\Square150x150Logo.png"
          Square44x44Logo="Assets\\Square44x44Logo.png">
        <uap:DefaultTile Wide310x150Logo="Assets\\Wide310x150Logo.png"
            Square310x310Logo="Assets\\Square310x310Logo.png"
            Square71x71Logo="Assets\\SmallTile.png" ShortName="COWBOY" />
        <uap:SplashScreen Image="Assets\\SplashScreen.png" />
      </uap:VisualElements>
    </Application>
  </Applications>
  <Capabilities>
    <rescap:Capability Name="runFullTrust" />
  </Capabilities>
</Package>
'''


def find_tool(name: str, env: str) -> Path:
    candidates = []
    if os.environ.get(env):
        candidates.append(Path(os.environ[env]))
    candidates.append(PACKAGING / "tools" / "sdk" / name)
    found = shutil.which(name)
    if found:
        candidates.append(Path(found))
    for base in (Path(r"C:\Program Files (x86)\Windows Kits\10\bin"),
                 Path(r"C:\Program Files\Windows Kits\10\bin")):
        if base.is_dir():
            candidates.extend(sorted(base.glob(f"*\\x64\\{name}"), reverse=True))
    for c in candidates:
        if c and c.is_file():
            return c
    raise SystemExit(
        f"找不到 {name}。请运行 .venv\\Scripts\\python.exe packaging\\fetch_msix_tools.py，"
        f"或设置环境变量 {env} 指向 {name}。")


def find_java() -> Path:
    candidates = []
    if os.environ.get("JAVA_HOME"):
        candidates.append(Path(os.environ["JAVA_HOME"]) / "bin" / "java.exe")
    if os.environ.get("JAVA"):
        candidates.append(Path(os.environ["JAVA"]))
    # 优先真实 JDK（Oracle 的 javapath 转发器对 Jsign 可能不可用）
    for base in (Path(r"C:\Program Files\Java"), Path(r"C:\Program Files\Eclipse Adoptium")):
        if base.is_dir():
            candidates.extend(sorted(base.glob("jdk*/bin/java.exe"), reverse=True))
    found = shutil.which("java")
    if found:
        candidates.append(Path(found))
    for c in candidates:
        if c and c.is_file():
            return c
    raise SystemExit("找不到 java.exe；Jsign 签名需要 Java 8+（本机可用 `java -version` 检查）。")


def find_jsign() -> Path:
    candidates = []
    if os.environ.get("JSIGN"):
        candidates.append(Path(os.environ["JSIGN"]))
    candidates += [PACKAGING / "tools" / "jsign-7.6.jar", DIST / "jsign-7.6.jar"]
    candidates += sorted(PACKAGING.glob("tools/jsign-*.jar"), reverse=True)
    candidates += sorted(DIST.glob("jsign-*.jar"), reverse=True)
    for c in candidates:
        if c and c.is_file():
            return c
    raise SystemExit(
        "找不到 jsign jar。请运行 .venv\\Scripts\\python.exe packaging\\fetch_msix_tools.py，"
        "或设置环境变量 JSIGN 指向 jsign-*.jar。")


def run(cmd: list[str], **kw) -> None:
    print("  $", " ".join(str(c) for c in cmd))
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def ensure_test_cert(subject: str) -> tuple[str, Path]:
    """创建/获取与清单 Publisher 同名的代码签名证书，导出 .cer/.pfx 并信任（CurrentUser）。"""
    cer = DIST / "CowboyTraderDev.cer"
    pfx = DIST / "CowboyTraderDev.pfx"
    ps = r'''
$ErrorActionPreference = "Stop"
$subject = "__SUBJECT__"
$cert = Get-ChildItem Cert:\CurrentUser\My |
    Where-Object { $_.Subject -eq $subject -and $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date).AddDays(30) } |
    Sort-Object NotAfter -Descending | Select-Object -First 1
if (-not $cert) {
    $cert = New-SelfSignedCertificate -Type CodeSigningCert -Subject $subject `
        -FriendlyName "COWBOY Trader Test Signing" -CertStoreLocation "Cert:\CurrentUser\My" `
        -KeyUsage DigitalSignature -KeyExportPolicy Exportable -NotAfter (Get-Date).AddYears(2)
}
$cerPath = "__CER__"
Export-Certificate -Cert $cert -FilePath $cerPath -Force | Out-Null
$pwd = ConvertTo-SecureString -String "cowboy" -AsPlainText -Force
Export-PfxCertificate -Cert $cert -FilePath "__PFX__" -Password $pwd -Force | Out-Null
try { Import-Certificate -FilePath $cerPath -CertStoreLocation "Cert:\CurrentUser\TrustedPeople" -ErrorAction Stop | Out-Null } catch { Write-Host "trustedpeople warn: $($_.Exception.Message)" }
try { Import-Certificate -FilePath $cerPath -CertStoreLocation "Cert:\CurrentUser\Root" -ErrorAction Stop | Out-Null } catch { Write-Host "root warn: $($_.Exception.Message)" }
Write-Output $cert.Thumbprint
'''.replace("__CER__", str(cer)).replace("__PFX__", str(pfx)).replace("__SUBJECT__", subject)
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        check=True, capture_output=True, text=True)
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not lines or len(lines[-1]) != 40:
        raise SystemExit(f"无法获取测试证书指纹：{proc.stdout!r} {proc.stderr!r}")
    for line in lines[:-1]:
        if "warn" in line:
            print("  " + line)
    print(f"  测试证书: {cer}  thumbprint={lines[-1]}")
    return lines[-1], pfx


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-dist", action="store_true", help="跳过 build_dist（复用 dist/CowboyTraderMsix）")
    parser.add_argument("--dist", default=str(DIST / "CowboyTraderMsix"))
    parser.add_argument("--stage", default=str(DIST / "msix-stage"))
    parser.add_argument("--identity", default=os.environ.get("MSIX_IDENTITY", IDENTITY_NAME))
    parser.add_argument("--publisher", default=os.environ.get("MSIX_PUBLISHER", PUBLISHER))
    parser.add_argument("--publisher-display", default=os.environ.get("MSIX_PUBLISHER_DISPLAY", PUBLISHER_DISPLAY))
    parser.add_argument("--display-name", default=os.environ.get("MSIX_DISPLAY_NAME", DISPLAY_NAME))
    args = parser.parse_args()
    print(f"Identity: {args.identity} | Publisher: {args.publisher}")
    print(f"PublisherDisplayName: {args.publisher_display} | DisplayName: {args.display_name}")

    dist_dir = Path(args.dist)
    stage = Path(args.stage)
    makeappx = find_tool("makeappx.exe", "MAKEAPPX")
    java = find_java()
    jsign = find_jsign()
    print(f"MakeAppx: {makeappx}\nJava: {java}\nJsign: {jsign}")

    if not args.skip_dist:
        print("[1/6] build_dist（MSIX 专用 launcher：存档写 LocalAppData）")
        venv_py = ROOT / ".venv" / "Scripts" / "python.exe"
        py = venv_py if venv_py.exists() else Path(sys.executable)
        run([py, PACKAGING / "build_dist.py", "--out", dist_dir,
             "--launcher", PACKAGING / "launcher_msix.cs"])
    if not (dist_dir / "CowboyTrader.exe").exists():
        raise SystemExit(f"缺少 {dist_dir}（先运行 build_dist）")

    print("[2/6] 组装 MSIX 目录 + 图标 + AppxManifest.xml")
    if stage.exists():
        shutil.rmtree(stage)
    shutil.copytree(dist_dir, stage,
                    ignore=shutil.ignore_patterns("saves", "__pycache__", "*.pyc"))
    write_assets(stage / "Assets")
    (stage / "AppxManifest.xml").write_text(
        build_manifest(args.identity, args.publisher, args.publisher_display,
                       args.display_name), encoding="utf-8")

    unsigned = DIST / f"{MSIX_BASENAME}.msix"
    signed = DIST / f"{MSIX_BASENAME}_signed.msix"
    upload = DIST / f"{MSIX_BASENAME}.msixupload"
    for p in (unsigned, signed, upload):
        if p.exists():
            p.unlink()

    print("[3/6] MakeAppx pack（未签名，用于 Store 上传）")
    run([makeappx, "pack", "/d", stage, "/p", unsigned, "/o"])

    print("[4/6] 生成本机自签名测试证书并用 Jsign 签名旁加载副本")
    thumb, pfx = ensure_test_cert(args.publisher)
    shutil.copy2(unsigned, signed)
    jsign_tmp = DIST / "jsign-tmp"
    jsign_tmp.mkdir(parents=True, exist_ok=True)
    run([java, f"-Djava.io.tmpdir={jsign_tmp.resolve()}", "-jar", jsign,
         "--keystore", pfx, "--storepass", "cowboy",
         "--storetype", "PKCS12", signed])
    print(f"  已签名: {signed.name}（证书指纹 {thumb}）")

    print("[5/6] 生成 .msixupload（ZIP：未签名 .msix，模仿 VS 的 Store 上传容器）")
    with zipfile.ZipFile(upload, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(unsigned, arcname=unsigned.name)

    print("[6/6] 结果")
    for p in (unsigned, signed, upload, DIST / "CowboyTraderDev.cer", DIST / "CowboyTraderDev.pfx"):
        size = p.stat().st_size if p.exists() else 0
        print(f"  {p.name}: {size / 1024 / 1024:.1f} MB")
    with zipfile.ZipFile(upload) as zf:
        print("  .msixupload 内容:", zf.namelist())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
