# Cowboy —— A 股「操盘手」模拟交易游戏

单机模拟交易游戏：玩家在一个由 5 万个 AI 账户构成的限价订单簿市场里交易单只股票，
用 PySide6 展示分时图、K 线、五档盘口和资产。

> 状态：**V3.18：修复「未点开始交易就能下单」——开始前/收盘后/读档后锁定买卖按钮、菜单与快捷键**。
> - 升级前分析：[docs/PROJECT_ANALYSIS.md](docs/PROJECT_ANALYSIS.md)
> - 升级计划与进度：[docs/UPGRADE_PLAN.md](docs/UPGRADE_PLAN.md)
> - AI 行为设计：[docs/AI_BEHAVIOR.md](docs/AI_BEHAVIOR.md)
> - UI 设计说明：[docs/UI.md](docs/UI.md)
> - 最新界面截图：[docs/ui_v19.png](docs/ui_v19.png)
> - V1 原代码归档：[legacy/v1](legacy/v1)

## 快速开始

```powershell
# 1) 建项目独立虚拟环境（已存在则跳过；本机无外网时自动离线自举）
powershell -ExecutionPolicy Bypass -File scripts\bootstrap_venv.ps1

# 2) 启动游戏（数据文件用相对路径，必须在 src 下运行）
cd src
..\.venv\Scripts\python.exe MainUI.py
```

## 跑模拟 / 看行情统计（无需界面）

```powershell
cd src
..\.venv\Scripts\python.exe ..\scripts\run_sim.py --days 3       # 行情/大盘/守恒报告
..\.venv\Scripts\python.exe ..\scripts\analyze_ai.py             # 画像分布与 AI 行为统计
```

`run_sim.py` 输出每天的：开盘/最高/最低/收盘、涨跌幅、振幅、成交笔数/股数/金额、换手率、
大盘指数与情绪、AI 委托/撤单/追价/画像动作、货币与股票守恒、负值账户、盘口挂单量。
调参时可用 `--accounts-per-tick`、`--index-tick-pct`、`--size-pct-base` 等覆盖 `MarketConfig` 字段。

## 测试

```powershell
.venv\Scripts\python.exe -m pytest
```

覆盖：撮合价格-时间优先/部分成交/多档穿价/撤单/盘口排序；账户冻结/成交/撤单/T+1/持仓成本与已实现盈亏；
订单生命周期（用户挂单索引/撤单释放/被动成交清理）；大盘指数每 tick 幅度与日线；
**每日涨跌停（按昨收计算、超价拒单、成交价不越界）**；AI 参考价 EMA 跟随成交；
按风险偏好分配的画像与交易逻辑（价值/处置/羊群/追涨/反转/抄底/彩票/噪声/日内 VWAP/机构）；
VWAP 短线客行为、纯订单流下无全局价格锚、AI 散户行为（活跃度 U 型、追涨、羊群、处置效应、恐慌、注意力、彩票偏好、流动性约束）；
随机长序列下的货币与股票守恒；5 万账户市场初始化与风险画像分配；存档/读档。

UI 冒烟测试与截图：`cd .. && .venv\Scripts\python.exe scripts\capture_ui.py`（离屏运行，输出 `docs/ui_v19.png`）。

## 目录

```
src/                运行代码
  config.py         所有可调参数（唯一配置入口，含画像/指数/情绪参数）
  DealMaker.py      限价订单簿 + 撮合引擎 + 用户挂单索引（价格由订单流产生）
  TradingAccount.py 账户账务（冻结/成交/撤单/日结，单一事实源）
  TradingModel.py   AI 画像决策（追涨/处置/彩票/羊群/反转/抄底/噪声/价值/日内 VWAP/机构）、报价、尺寸、追价
  MarketIndex.py    大盘指数（每 tick ±0.02% 随机变化）
  Market.py         市场（5 万账户、风险分类→画像分配、指数/情绪/消息、订单生命周期、存档）
  MainUI.py         入口（python MainUI.py）
  ui/               专业终端界面：theme.py（主题）、charts.py（自绘分时/K线）、
                    widgets.py（盘口/资产/下单/委托成交持仓）、main_window.py（主窗口）
  Tools.py          Decimal / 交易日工具
  original_data.pkl 历史日 K 数据（60 根，2025-10-16 ~ 2026-01-09）
tests/              pytest 回归测试
scripts/            bootstrap_venv.ps1（环境）、run_sim.py（模拟）、analyze_ai.py（行为统计）、capture_ui.py（截图）
docs/               分析报告、升级计划、AI 行为设计、UI 截图
analysis/           升级前的缺陷复现脚本与独立审计报告（历史证据，可删）
legacy/             V1 原代码归档；src 中原型文件说明
```

## 关键设计（V3）

- **价格完全由买卖压力产生（纯订单流）**：AI 一部分下「主动单」（穿价限价单）吃盘口，一部分下「被动单」排队；
  引擎按价格-时间优先撮合，最后一笔成交价即最新价。没有外力直接改价。
  **没有全局的均值回归/昨收锚定项**；价格方向只来自各画像的订单行为。
- **玩家初始持仓**：**100 万股** + 5000 万现金；其余 **2.99 亿股**分散给 5 万 AI 账号（总股本 3 亿股）。
- **资产口径**：`持仓市值 = 现价 × 总持仓`；`总盈亏 = 当前总资产 − 初始总资产`（资产卡展示金额，`总收益率 = 总盈亏 / 初始总资产`）；
  `今日盈亏 = 当前总资产 − 当日开盘时总资产`。不再展示「浮动盈亏」，持仓页签也只保留 持仓/可卖/成本/现价。
- **分时图**：个股价格折线 + **分时均价线**（当日累计成交额 / 累计成交量，VWAP 曲线，金色实线）；
  下方每 10 tick（15 秒）一根成交量柱；纵轴以昨收为中心；不再显示「大盘归一」曲线（大盘仍在顶部栏）。
- **AI 按风险偏好分类（1~5 档）**：总资产 → 风险档 → 不同交易逻辑（价值/处置/羊群/追涨/反转/抄底/彩票/噪声/日内 VWAP），
  财富前 5% 为机构。共 10 类画像；每类有自己的频率、仓位、主动/被动、敏感度与基于持仓成本的行为
  （浮盈卖出、亏损死扛、越跌越买、深度亏损恐慌）；行为依据见 [docs/AI_BEHAVIOR.md](docs/AI_BEHAVIOR.md)。
- **日内 VWAP 短线客（`day_trader`）**：约 27.5% 的账户；围绕当日成交量加权均价高抛低吸
  （`vwap_sens`），是唯一使用「当日均价」的画像——均价附近的短线炒作来自这部分投机者的订单，不是全局规则。
- **大盘指数**：每 tick 在 ±0.02% 内随机变化，影响 AI 的方向与激进程度；不反向强制个股价格。
- **订单生命周期**：AI 会撤单、追价；挂单总量有上限，不会无限堆积。
- **情绪与消息**：指数动量/个股涨跌驱动情绪，偶发利好/利空消息放大情绪（只影响 AI 行为）。
- **每个 AI 都评估自己的盈利情况**：以持仓成本计算浮盈/浮亏，所有画像都有基础强度
  （`universal_profit_sell=0.6`、`universal_loss_buy=0.5`）：
  - 浮盈越高 → 卖出意愿越强：`score -= (disposition_sens + 0.6) × min(浮盈%/(2×profit_take_pct), 4)`；
  - 浮亏越深 → 买入意愿越强：`score += (avg_down_sens + 0.5) × min(|浮亏%|/10, 3)`；
  - 极端亏损+市场下跌时仍保留 `panic_sens` 恐慌卖出，可与买入项对抗；
  - 实测（中性行情，盈利 1%→5% 卖出比例、亏损 2%→10% 买入比例均上升；如机构 55%→63% 卖出、64%→99% 买入；
    抄底型 86%→100% 买入）。
- **日内节奏**：开盘 5 分钟（09:30–09:35）与收盘前 5 分钟（09:55–10:00）交易高度活跃，
  中间 20 分钟非常清淡；高活跃与清淡之间用 **4 分钟平滑过渡**（`activity_ramp_minutes=4`，smoothstep），
  不是阶梯突变。实测每 5 分钟下单量：
  **18,063 / 8,597 / 1,740 / 1,773 / 8,504 / 19,229**（09:35–09:39 渐降、09:51–09:55 渐升）。
- **涨跌停时的 AI 行为**：
  - 涨停：整体交易 AI 大幅减少（普通画像活跃度 ×0.10）；若「看好后市」（情绪/大盘/个股强度），
    追高型画像（追涨/彩票/羊群/机构等）仍会以涨停价挂买单追高；
  - 跌停：整体也偏淡（×0.40），但抄底型画像（抄底/反转/价值/日内短线/机构）会在跌停价上方 1~3 tick
    挂买单抄底，尝试把价格从跌停价抬起来；
  - 实测强制涨停 400 tick：3,963 笔委托（9.9 笔/tick，约为平时 48 笔/tick 的 20%），其中追高 3,054 笔；
    强制跌停：25 tick 后就被抄底盘撬开，期间 1,548 笔中买入 1,427 / 卖出 121（其中抄底 775 笔），
    价格从 6.35 回到 6.83。
- **账务单一事实源**：下单冻结 / 成交 / 撤单 / 日结 四个动作更新资金与持仓，
  订单簿与账户不允许各自为政；货币与股票守恒由测试保证。
- **每日涨跌停**：以昨收为基准 ±10%，价格四舍五入到分；引擎强制校验（超出直接拒单），
  玩家与 AI 都受限制；顶部栏展示涨停/跌停价，触及涨停/跌停时有标记。
- **AI 报价跟随最新价**：AI 的参考价用 EMA 跟随成交价（只用于各画像短线信号与报价），配合「过期委托优先撤单/重挂」，
  玩家把价格推高后，五档报价会围绕新价位展开，而不是继续挂在开盘价附近；这是报价行为，不是改价。
- **收盘顺序**：先撤掉全部委托释放冻结，再做 T+1 日结（修复 V1 的结算顺序 bug）。
- **交易前锁定**：未点击「开始交易」、当天收盘后、读档后以及游戏结束时，买入/卖出按钮、
  `交易 → 买入/卖出` 菜单（F1/F2）全部禁用；`_do_trade` 也会拒绝并提示「请先点击『开始交易』」。
  点击「开始交易」（或 Space）后才解锁；暂停时仍可调整/撤单（暂停只冻结行情）。
- **专业交易终端 UI**：顶部菜单（文件/交易/帮助，委托与成交为独立窗口）、深色主题、自绘分时/K线
  （QPainter，单次刷新 3~6ms，旧版 254ms）、五档深度条与盘口统计**左右并排、内容顶部对齐**、资产/盈亏、
  下单面板（步进按钮显示 **+/-**、快捷手数、买一现价卖一、**下单反馈**）、持仓（4 列自适应）、开始暂停/保存读取、
  快捷键（Space/F1/F2/Ctrl+S/Ctrl+O）。界面中不再出现 600778（顶部只保留品牌与价格，图表标题为「分时」「日K」，
  持仓表不再有代码列）。日K 标题上移且不再有超出范围的刻度线横穿标题。
  交易价格输入**不随行情 tick 跳动**。分时图**一开始就显示完整交易时段（09:30–10:00，现实 30 分钟）与收盘时间**，
  折线**每 10 个 tick（15 秒）才形成一个固定点**（该 10 tick 结束时的成交价，1200 tick/天 → 120 点/天），
  下方**每 10 个 tick 形成一根固定成交量柱**（只画走完的 10 tick，不画未完成段的临时柱子），
  未交易的未来时段用淡色遮罩区分。详见 [docs/UI.md](docs/UI.md)。

## 安装包（Windows x64 MSI / GitHub Release）

**已发布到 GitHub**：仓库 [Brucewei777/cowboy-trader](https://github.com/Brucewei777/cowboy-trader)

- Release 页面：<https://github.com/Brucewei777/cowboy-trader/releases/tag/v1.0.0>
- **MSI 直接下载（Release，302 跳转）**：<https://github.com/Brucewei777/cowboy-trader/releases/download/v1.0.0/CowboyTrader-Setup-1.0.0-x64.msi>
  （59,240,448 字节，SHA256 `feabe45c6ecaef631c039c716a9dd895f368a10e44cf352d7eea98e6fa053068`；
  由 GitHub Actions 在 `v1.0.0` tag 上自动构建）
- **不重定向直链（raw，HTTP 200）**：<https://raw.githubusercontent.com/Brucewei777/cowboy-trader/downloads/CowboyTrader-Setup-1.0.0-x64.msi>
  （同一个 CI 版 MSI，放在独立分支 `downloads`；实测无 302、Content-Type `application/octet-stream`、SHA256 与 Release 资产一致。
  Release 下载地址本身固定会 302 到 `release-assets.githubusercontent.com`，raw 直链没有跳转；代价是仓库多约 59MB）
- 已验证：公开下载成功（HTTP 200）；安装退出码 0；`%LOCALAPPDATA%\CowboyTrader` 与开始菜单/桌面快捷方式正常；
  安装后应用可启动；卸载退出码 0（运行后生成的 `__pycache__`/存档会保留，属正常现象）。
- 本地也保留了一份本机构建：`dist\CowboyTrader-Setup-1.0.0-x64.msi`（58.9 MB，SHA256 `0FA8D3EC8E4432AE1FFF6459145A3EC23E96E3DC3454EF89F5DFC912F5741661`；
  内置 Python 3.13；Release 资产内置 Python 3.12，功能相同）。
- 双击安装（当前用户安装，无需管理员权限，安装到 `%LOCALAPPDATA%\CowboyTrader`），
  自动创建开始菜单 / 桌面「COWBOY 操盘手」快捷方式；无需安装 Python；
- 重新打包：`powershell -ExecutionPolicy Bypass -File packaging\build_all.ps1`
  （需要 `.venv` 与带 `msilib` 的 Python 3.12；详见 [packaging/README.md](packaging/README.md)）。
- 自动发布：`.github/workflows/build-msi.yml` 在推送 `v*` tag 时构建 MSI 并创建 Release
  （本次 workflow run 成功：<https://github.com/Brucewei777/cowboy-trader/actions/runs/49484755506>）；
  以后更新代码后推送 `main`、再打新 tag（如 `v1.0.1`）即可生成新 Release。

## MSIX / .msixupload（模仿 Visual Studio「Create App Packages」）

模仿 Visual Studio 的 Store 打包流程：`MakeAppx pack` → 生成未签名 `.msix` → 打成 `.msixupload`（ZIP 容器），
并另用自签名测试证书签一份 `_signed.msix` 供旁加载。Release v1.0.0 附件：

- **Store 上传包 `.msixupload`（Release，302）**：<https://github.com/Brucewei777/cowboy-trader/releases/download/v1.0.0/CowboyTrader_1.0.0.0_x64.msixupload>
  （64,831,469 字节，SHA256 `be0c783515430ed25b01388ef2fe057f9cc766a23686caed2a9f10888e1e9bb3`；ZIP 内含未签名 `.msix`）
  **不重定向直链（raw，HTTP 200）**：<https://raw.githubusercontent.com/Brucewei777/cowboy-trader/downloads/CowboyTrader_1.0.0.0_x64.msixupload>
- **旁加载签名版**：<https://github.com/Brucewei777/cowboy-trader/releases/download/v1.0.0/CowboyTrader_1.0.0.0_x64_signed.msix>
  （66,022,583 字节；签名证书 `CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610`；需信任证书后才显示 Valid）
  **不重定向直链（raw）**：<https://raw.githubusercontent.com/Brucewei777/cowboy-trader/downloads/CowboyTrader_1.0.0.0_x64_signed.msix>
- **未签名 `.msix`**：<https://github.com/Brucewei777/cowboy-trader/releases/download/v1.0.0/CowboyTrader_1.0.0.0_x64.msix>
- **测试证书**：<https://github.com/Brucewei777/cowboy-trader/releases/download/v1.0.0/CowboyTraderDev.cer>
  （raw：<https://raw.githubusercontent.com/Brucewei777/cowboy-trader/downloads/CowboyTraderDev.cer>）
- raw 直链已实测：`HEAD` 200、无 302，完整下载 MSI/`.msixupload`/`_signed.msix` 的 SHA256 均与 Release 资产一致。

说明与限制（详见 [packaging/MSIX.md](packaging/MSIX.md)）：

- MSIX 产品身份已按 Partner Center「产品管理 → 产品标识」对齐：
  `Identity Name="BruceWei.4054CF738D09"`、`Publisher="CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610"`、
  `PublisherDisplayName="Bruce Wei"`、`DisplayName="新操盘手"`（保留的应用名称）；
  包系列名应为 `BruceWei.4054CF738D09_kzj7dt9zjqka0`；`.msixupload` 内为未签名包，由 Store 重签。
- 本机不是管理员且未开开发者模式，无法把测试证书装进**本机**受信任根，因此 `Add-AppxPackage` 本地安装**未能在本机验证成功**
  （报 `0x800B0109` 根证书不受信任）；已验包结构（MakeAppx unpack）、`.msixupload` 内容、Jsign 签名 `Valid`、
  以及包内应用/存档路径重定向（`COWBOY_SAVE_DIR=%LOCALAPPDATA%\CowboyTrader\saves`）。
  本地安装请先把 `CowboyTraderDev.cer` 装到本机受信任根（管理员），再双击 `_signed.msix`。
  （测试证书主题已随 Store Publisher 改为 `CN=865C0DE1-97B0-4CC8-9775-8BBE4EA2D610`；本机未信任时签名状态会显示 UnknownError。）
- MSIX 的安装目录只读，存档写 `%LOCALAPPDATA%\CowboyTrader\saves`（MSI 仍写安装目录 `saves\`）；MSIX 不创建桌面快捷方式，
  由开始菜单磁贴启动；卸载走 设置 → 应用。
- 重新生成：`packaging/fetch_msix_tools.py`（下载 MakeAppx + Jsign）→ `packaging/build_msix.py`（需要 Java）。

## 环境说明

项目原本依赖 IntelliJ 里指向另一个项目（`VedioGen/modules/.venv`）的解释器。
`scripts/bootstrap_venv.ps1` 会优先联网安装 `requirements.txt`；若当前机器无外网，
则从该已有环境离线拷贝依赖到本项目 `.venv`，保证项目自身可独立运行。
数据抓取依赖（akshare）见 `requirements-data.txt`，仅刷新历史行情时需要。
