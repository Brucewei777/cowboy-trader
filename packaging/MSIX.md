# MSIX / .msixupload（模仿 Visual Studio「Create App Packages」）

> 产物在 GitHub Release v1.0.0：
> <https://github.com/Brucewei777/cowboy-trader/releases/tag/v1.0.0>

## 产物

| 文件 | 说明 | 大小 | SHA256 |
|---|---|---|---|
| `CowboyTrader_1.0.0.0_x64.msixupload` | **Store 提交容器**：ZIP，内含未签名的 `CowboyTrader_1.0.0.0_x64.msix` | 64,831,469 B | `be0c783515430ed25b01388ef2fe057f9cc766a23686caed2a9f10888e1e9bb3` |
| `CowboyTrader_1.0.0.0_x64.msix` | 未签名 MSIX（`makeappx pack` 直接产物） | 66,022,371 B | `3f0b7435b8cad173b630ccc145fb613db1faf626c8319b06c5900e4fbd000bf0` |
| `CowboyTrader_1.0.0.0_x64_signed.msix` | 用 Store Publisher 同名自签名测试证书（`CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610`）签名，供旁加载测试 | 66,022,583 B | `fcc83d14829bf417f0490581493e2a5e591bf9d1e46d2a16da612ae122ee0661` |
| `CowboyTraderDev.cer` | 自签名测试证书公钥 | 778 B | — |

Release 下载页：
<https://github.com/Brucewei777/cowboy-trader/releases/tag/v1.0.0>
（可直接下载上述四个附件；MSI 的直链在 README 中另有说明。）

**不重定向直链（raw.githubusercontent.com，HTTP 200 无 302；实测 SHA256 与 Release 资产一致）**：

- `.msixupload`：<https://raw.githubusercontent.com/Brucewei777/cowboy-trader/downloads/CowboyTrader_1.0.0.0_x64.msixupload>
- `_signed.msix`：<https://raw.githubusercontent.com/Brucewei777/cowboy-trader/downloads/CowboyTrader_1.0.0.0_x64_signed.msix>
- `CowboyTraderDev.cer`：<https://raw.githubusercontent.com/Brucewei777/cowboy-trader/downloads/CowboyTraderDev.cer>
- （MSI：<https://raw.githubusercontent.com/Brucewei777/cowboy-trader/downloads/CowboyTrader-Setup-1.0.0-x64.msi>）
- 未签名 `.msix` 仍只在 Release（302）；`.msixupload` 内已包含它。
- 这些副本位于 `downloads` 分支（与 `main` 独立；仓库因此多约 190MB）；Release 资产链接本身固定 302 到 `release-assets.githubusercontent.com`。

## 与 Visual Studio 打包的对应关系

VS 的「创建应用包 → Microsoft Store」最终也是：

1. 用 `MakeAppx.exe pack` 生成未签名 `.msix`（或 `.msixbundle`）；
2. 签名（可选；Store 上传包通常不带本地测试签名，Store 会重新签名）；
3. 把 `.msix`（以及有 PDB 时的 `.appxsym` 符号 ZIP）打成 ZIP，扩展名改成 `.msixupload`。

本仓库用脚本复现同样流程：

- **MakeAppx**：来自 `Microsoft.Windows.SDK.BuildTools` NuGet 包（`packaging/tools/sdk`，不提交，`fetch_msix_tools.py` 自动下载）；
- **签名**：本机 `signtool.exe` 对 APPX/MSIX 报 `This file format cannot be signed because it is not recognized`（对 PE 正常），因此改用开源 **Jsign 7.6**（`jsign-7.6.jar`，需要 Java）给旁加载副本签名；测试证书主题必须与清单 `Publisher` 一致（`CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610`）。本机未把该证书装入受信任根，`Get-AuthenticodeSignature` 会显示 `UnknownError`；导入 `dist\CowboyTraderDev.cer` 到受信任根后才为 `Valid`；
- **`.msixupload`**：Python `zipfile` 打成 ZIP（`ZIP_DEFLATED`），内容只有 `CowboyTrader_1.0.0.0_x64.msix`（未签名）。Python 应用没有 PDB，所以没有 `.appxsym`（VS 在无符号文件时同样不会生成；Store 的符号包是可选的）。

## MSIX 清单（`AppxManifest.xml`）

- Identity：`Name="BruceWei.4054CF738D09"`，`Version="1.0.0.0"`，`ProcessorArchitecture="x64"`，`Publisher="CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610"`，`PublisherDisplayName="Bruce Wei"`，`DisplayName="新操盘手"`（已与 Partner Center「产品标识」及保留的应用名称对齐）；
- 桌面全信任应用：`EntryPoint="Windows.FullTrustApplication"` + `<rescap:Capability Name="runFullTrust" />`；
- 启动：`CowboyTrader.exe`（MSIX 专用启动器，启动 `python\pythonw.exe app\MainUI.py`）；
- 图标：`Assets/` 下 `StoreLogo.png`、`Square44x44Logo.png`、`Square150x150Logo.png`、`Square310x310Logo.png`、`Wide310x150Logo.png`、`SmallTile.png`、`SplashScreen.png`（由脚本用 Pillow 生成）；
- Dependencies：`Windows.Desktop`，最低 10.0.17763.0；
- 目标：Windows 10 1809+ / Windows 11 x64。

### 只读安装目录与存档

MSIX 安装到 `C:\Program Files\WindowsApps\...`（只读），不能把存档写进安装目录。因此：
- `packaging/launcher_msix.cs` 启动器设置 `COWBOY_SAVE_DIR=%LOCALAPPDATA%\CowboyTrader\saves` 与 `PYTHONDONTWRITEBYTECODE=1`；
- `src/config.py` 的 `save_file` 支持 `COWBOY_SAVE_DIR` 环境变量（未设置时仍为项目根目录 `saves/`，MSI/开发模式行为不变）；
- MSIX 启动器只用于 MSIX 包；MSI 的 `launcher.cs` 未改，存档仍在安装目录 `saves\`（与 v1.0.0 MSI 一致）。
- 卸载 MSIX 不会删除 `%LOCALAPPDATA%\CowboyTrader\saves`（用户数据）。

## 本地构建

前提：`.venv`、Python 3.12（msilib，仅 MSI 需要）、Java 8+（Jsign）、Windows（证书 API）。

```powershell
cd C:\private\Work\Cowboy
# 1) 下载 MakeAppx 与 Jsign 到 packaging/tools（不提交）
.venv\Scripts\python.exe packaging\fetch_msix_tools.py
# 2) 组装 + 生成图标/manifest + MakeAppx + Jsign + .msixupload
.venv\Scripts\python.exe packaging\build_msix.py
# 若 dist\CowboyTraderMsix 已是最新：
.venv\Scripts\python.exe packaging\build_msix.py --skip-dist
```

说明：
- `build_msix.py` 会重新运行 `build_dist.py --launcher packaging/launcher_msix.cs --out dist/CowboyTraderMsix`，然后复制到 `dist/msix-stage`、生成图标和 `AppxManifest.xml`；
- 证书：脚本用 `New-SelfSignedCertificate` 创建/复用与清单 `Publisher` 同名的证书（当前为 `CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610`，CurrentUser\My），导出 `dist\CowboyTraderDev.cer` / `.pfx`（测试密码 `cowboy`），并尝试导入 `CurrentUser\TrustedPeople` / `CurrentUser\Root`；
- MakeAppx、证书库、AppX 部署在本机受限沙箱中需要非沙箱权限运行。

## 本地安装测试状态（重要）

- **已验证**：
  - `makeappx pack` 成功；`makeappx unpack` 可还原全部 4859 个文件；
  - `.msixupload` 是合法 ZIP，内部 `CowboyTrader_1.0.0.0_x64.msix` 与单独未签名包逐字节一致；
  - 已签名副本包含 `AppxSignature.p7x`，签名者为 `CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610`（本机未把新证书装入受信任根，`Get-AuthenticodeSignature` 显示 `UnknownError`；把 `CowboyTraderDev.cer` 装入受信任根后为 `Valid`）；
  - 包内应用本体在 `dist/CowboyTraderMsix` 下可离屏启动、正常运行，`COWBOY_SAVE_DIR` 覆盖生效（存档写到指定目录，不写安装目录）。
- **未能在这台机器完成**：`Add-AppxPackage` 安装签名 MSIX。
  本机不是管理员且未启用开发者模式；`Add-AppxPackage` 要求签名根证书位于**本机**受信任根（`0x800B0109`），
  而 `certutil -user -addstore Root` 只进当前用户根存储，不够；`LocalMachine\Root` 需要管理员权限。
  这不是包结构错误（签名/Authenticode 已通过），在普通机器上按下面步骤即可安装。

### 在本机/其他机器安装

**Store 上传**：把 `CowboyTrader_1.0.0.0_x64.msixupload` 上传到 Partner Center 的「包」页面（注意先替换身份，见下节）。

**旁加载（signed.msix）**：

1. 以管理员身份把测试证书装到**本地计算机 → 受信任的根证书颁发机构**：
   ```powershell
   certutil -addstore Root dist\CowboyTraderDev.cer
   ```
   或双击 `CowboyTraderDev.cer` → 安装证书 → 本地计算机 → 受信任的根证书颁发机构。
   若只做当前用户：`Import-Certificate -FilePath dist\CowboyTraderDev.cer -CertStoreLocation Cert:\CurrentUser\Root`（会弹安全确认）。
2. 双击 `CowboyTrader_1.0.0.0_x64_signed.msix` 安装（或 `Add-AppxPackage -Path ...`）；
3. 开始菜单出现「COWBOY 操盘手」；卸载在 设置 → 应用。

> 不要直接双击 `.msixupload`（它是给 Partner Center 的上传容器，不是安装包）；本地安装用 `_signed.msix`。

## 提交 Microsoft Store 的身份（已对齐）

当前 `packaging/build_msix.py` 常量已经是 Partner Center 的值：

```python
IDENTITY_NAME = "BruceWei.4054CF738D09"          # 标识名称
PUBLISHER = "CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610"
PUBLISHER_DISPLAY = "Bruce Wei"                   # 发布者显示名称
DISPLAY_NAME = "新操盘手"                          # 保留的应用显示名称
```

生成包的系列名应为 `BruceWei.4054CF738D09_kzj7dt9zjqka0`；`Package/Properties/DisplayName` 与
`uap:VisualElements DisplayName` 均为 `新操盘手`。若 Partner Center 产品标识/保留名称变化，用命令行覆盖后重建：

```powershell
.venv\Scripts\python.exe packaging\build_msix.py --skip-dist ^
  --identity "BruceWei.4054CF738D09" ^
  --publisher "CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610" ^
  --publisher-display "Bruce Wei" --display-name "新操盘手"
```

说明：本地测试证书只是供旁加载验证用；提交 Store 直接上传**未签名**的 `.msixupload`，由 Store 重签。
若需要符号包 `.appxsym`：当前 Python 载荷无 PDB，故未生成；可选。

## 与 MSI 的关系

- MSI：经典 per-user 安装，装到 `%LOCALAPPDATA%\CowboyTrader`，开始菜单/桌面快捷方式由 MSI 创建；存档在安装目录 `saves\`；已完整验证安装/卸载（v1.0.0 的 MSI 早前已验证）。
- MSIX：包身份部署到 `WindowsApps`，开始菜单项来自清单，无桌面快捷方式；存档在 `%LOCALAPPDATA%\CowboyTrader\saves`；卸载由系统管理。
- 两者可独立存在；同时安装会得到两个桌面入口（MSIX 开始菜单项与 MSI 快捷方式），存档目录不同。
