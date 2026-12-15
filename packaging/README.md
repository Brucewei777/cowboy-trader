# 打包与发布（MSI / GitHub）

本目录把游戏打成一个 **无需安装 Python 的 Windows x64 MSI**，并附带 GitHub Actions 自动构建/发布配置。

## 本地一键构建

前提（本机已满足）：

- 项目根目录有 `.venv`（PySide6 / pandas / numpy；见 `scripts/bootstrap_venv.ps1`、`requirements.txt`）
- Python 3.12（带 `msilib`，用于生成 MSI；本机是 `py -3.12`）
- .NET Framework 的 `csc.exe`（编译启动器 `launcher.cs`，Windows 自带）

```powershell
cd C:\private\Work\Cowboy
powershell -ExecutionPolicy Bypass -File packaging\build_all.ps1
```

产物：

| 文件 | 说明 |
|---|---|
| `dist\CowboyTrader\` | 便携运行目录（约 170 MB）：`CowboyTrader.exe` 启动器 + 便携 Python + 精简 PySide6/pandas/numpy + `app\` |
| `dist\CowboyTrader-Setup-1.0.0-x64.msi` | 安装包（约 59 MB），当前用户安装到 `%LOCALAPPDATA%\CowboyTrader`，无需管理员权限 |

也可以分步执行：

```powershell
.venv\Scripts\python.exe packaging\build_dist.py
py -3.12 packaging\build_msi.py
```

## 打包原理

- `build_dist.py`（用项目 `.venv` 运行）：
  - 复制 Python 3.13 运行时（`python.exe/pythonw.exe/python313.dll/DLLs/Lib`，排除 `test`、`tkinter`、`site-packages` 等）；
  - 复制精简依赖：`PySide6` 仅保留 QtCore/QtGui/QtWidgets + 平台插件；`shiboken6`、`pandas`、`numpy`、`dateutil`、`pytz`、`tzdata`、`six`；
  - 复制 `src` 中运行所需文件与 `original_data.pkl` 到 `app\`；
  - 用 `csc.exe` 编译 `CowboyTrader.exe`（启动 `python\pythonw.exe app\MainUI.py`）。
- `build_msi.py`（用 **Python 3.12** 的 `msilib` 运行，3.13 已移除 `msilib`）：
  - 生成 per-user MSI（`ProgramMenuFolder`/`DesktopFolder` 快捷方式、`LocalAppDataFolder\CowboyTrader` 安装目录、标准安装/卸载序列）；
  - 文件通过 `FCICreate` 打进内嵌 `cab1.cab`；安装包不含 `saves`、`__pycache__`、`*.pyc`。
- 存档路径：`app/config.py` 的 `save_file = <安装目录>\saves\cowboy_save.pkl`，安装在用户目录下可写。

## 本地验证

```powershell
# 静默安装（当前用户，无需管理员）
msiexec /i dist\CowboyTrader-Setup-1.0.0-x64.msi /qn /l*v dist\install.log
# 检查
dir "$env:LOCALAPPDATA\CowboyTrader"
# 卸载
msiexec /x dist\CowboyTrader-Setup-1.0.0-x64.msi /qn /l*v dist\uninstall.log
```

已验证：安装成功（退出码 0，安装目录/开始菜单与桌面快捷方式存在，安装后程序可启动）；
卸载成功（退出码 0，安装目录与快捷方式清除）。

> 注意：在受限沙箱里 `msiexec` 可能报 `0x80070005`（连不上 Windows Installer 服务），需要在正常桌面会话中安装。

## 已发布（v1.0.0）

- 仓库：<https://github.com/Brucewei777/cowboy-trader>
- Release：<https://github.com/Brucewei777/cowboy-trader/releases/tag/v1.0.0>
- MSI 下载：<https://github.com/Brucewei777/cowboy-trader/releases/download/v1.0.0/CowboyTrader-Setup-1.0.0-x64.msi>
  （59,240,448 字节，SHA256 `feabe45c6ecaef631c039c716a9dd895f368a10e44cf352d7eea98e6fa053068`，CI 构建；Release 地址会 302 跳转）
- **不重定向直链（raw）**：<https://raw.githubusercontent.com/Brucewei777/cowboy-trader/downloads/CowboyTrader-Setup-1.0.0-x64.msi>
  （同一 MSI 副本放在 `downloads` 分支，实测 HTTP 200 无跳转；分支通过 `git push origin downloads` 维护）
- 本次 Actions：<https://github.com/Brucewei777/cowboy-trader/actions/runs/49484755506>（success）

## 以后如何发布新版本

`.github/workflows/build-msi.yml` 在推送 `v*` tag 时自动构建并创建 Release：

```powershell
git push origin main
git tag v1.0.1
git push origin v1.0.1
```

`workflow_dispatch` 手动触发时只上传 artifact（不创建 Release）。本地也已有 `v1.0.0` tag 与 `origin`；
首次推送使用的是 `git push -u origin main` + `git push origin v1.0.0`。

推送后 `.github/workflows/build-msi.yml` 会：

1. 在 `windows-latest` 上用 Python 3.12 安装 PySide6/pandas/numpy；
2. 运行 `packaging/build_dist.py` 与 `packaging/build_msi.py`；
3. 上传 `CowboyTrader-MSI` 构建产物；
4. 对 `v*` tag 创建 GitHub Release 并附上 `CowboyTrader-Setup-1.0.0-x64.msi`。

Release 下载链接形如：

```
https://github.com/<你的用户名>/<仓库名>/releases/download/v1.0.0/CowboyTrader-Setup-1.0.0-x64.msi
```

也可以不用 Actions，直接手动上传：

```powershell
gh release create v1.0.0 dist\CowboyTrader-Setup-1.0.0-x64.msi `
  --title "COWBOY 操盘手 v1.0.0" --notes-file packaging\RELEASE_NOTES.md
```

（`gh` 需要先 `gh auth login`。没有 `gh` 时可在 GitHub 网页上 New release 并拖入 MSI。）

## MSIX / .msixupload

MSIX / Store 上传包的构建、产物、签名、身份替换与本地安装说明见 [MSIX.md](MSIX.md)。

```powershell
.venv\Scripts\python.exe packaging\fetch_msix_tools.py   # MakeAppx + Jsign（不提交）
.venv\Scripts\python.exe packaging\build_msix.py         # dist\CowboyTrader_1.0.0.0_x64*.msix / .msixupload
```

## 版本号

`packaging/build_msi.py` 顶部 `VERSION = "1.0.0"` 与工作流里校验的文件名固定为这个版本；
升级时同时修改 `packaging/build_msi.py` 的 `VERSION` 和 `.github/workflows/build-msi.yml` 的校验文件名，并打新 tag。
