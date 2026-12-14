# Cowboy —— A 股「操盘手」模拟交易游戏

单机模拟交易游戏：玩家在一个由 5 万个 AI 账户构成的限价订单簿市场里交易单只股票（600778），
用 PySide6 展示分时图、K 线、五档盘口和资产。

> 状态：**V3.11：tick 总数 1800/天（每 tick 1 秒）；分时图每 10 个 tick 画一个点并统计一根成交量（180 点/天）**。
> - 升级前分析：[docs/PROJECT_ANALYSIS.md](docs/PROJECT_ANALYSIS.md)
> - 升级计划与进度：[docs/UPGRADE_PLAN.md](docs/UPGRADE_PLAN.md)
> - AI 行为设计：[docs/AI_BEHAVIOR.md](docs/AI_BEHAVIOR.md)
> - UI 设计说明：[docs/UI.md](docs/UI.md)
> - 最新界面截图：[docs/ui_v13.png](docs/ui_v13.png)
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

UI 冒烟测试与截图：`cd .. && .venv\Scripts\python.exe scripts\capture_ui.py`（离屏运行，输出 `docs/ui_v13.png`）。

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
  original_data.pkl 600778 的 60 根日 K（2025-10-16 ~ 2026-01-09）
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
- **AI 按风险偏好分类（1~5 档）**：总资产 → 风险档 → 不同交易逻辑（价值/处置/羊群/追涨/反转/抄底/彩票/噪声/日内 VWAP），
  财富前 5% 为机构。共 10 类画像；每类有自己的频率、仓位、主动/被动、敏感度与基于持仓成本的行为
  （浮盈卖出、亏损死扛、越跌越买、深度亏损恐慌）；行为依据见 [docs/AI_BEHAVIOR.md](docs/AI_BEHAVIOR.md)。
- **日内 VWAP 短线客（`day_trader`）**：约 27.5% 的账户；围绕当日成交量加权均价高抛低吸
  （`vwap_sens`），是唯一使用「当日均价」的画像——均价附近的短线炒作来自这部分投机者的订单，不是全局规则。
- **大盘指数**：每 tick 在 ±0.02% 内随机变化，影响 AI 的方向与激进程度；不反向强制个股价格。
- **订单生命周期**：AI 会撤单、追价；挂单总量有上限，不会无限堆积。
- **情绪与消息**：指数动量/个股涨跌驱动情绪，偶发利好/利空消息放大情绪（只影响 AI 行为）。
- **日内 U 型活跃度**：开盘/收盘时段下单更密集。
- **账务单一事实源**：下单冻结 / 成交 / 撤单 / 日结 四个动作更新资金与持仓，
  订单簿与账户不允许各自为政；货币与股票守恒由测试保证。
- **每日涨跌停**：以昨收为基准 ±10%，价格四舍五入到分；引擎强制校验（超出直接拒单），
  玩家与 AI 都受限制；顶部栏展示涨停/跌停价，触及涨停/跌停时有标记。
- **AI 报价跟随最新价**：AI 的参考价用 EMA 跟随成交价（只用于各画像短线信号与报价），配合「过期委托优先撤单/重挂」，
  玩家把价格推高后，五档报价会围绕新价位展开，而不是继续挂在开盘价附近；这是报价行为，不是改价。
- **收盘顺序**：先撤掉全部委托释放冻结，再做 T+1 日结（修复 V1 的结算顺序 bug）。
- **专业交易终端 UI**：顶部菜单（文件/交易/帮助，委托与成交为独立窗口）、深色主题、自绘分时/K线
  （QPainter，单次刷新 3~6ms，旧版 254ms）、五档深度条与盘口统计**左右并排**、资产/盈亏、
  下单面板（步进/快捷手数/买一现价卖一/**下单反馈**）、持仓、开始暂停/保存读取、快捷键（Space/F1/F2/Ctrl+S/Ctrl+O）。
  交易价格输入**不随行情 tick 跳动**。分时图**一开始就显示完整交易时段（09:30–10:00）与收盘时间**，
  折线**每 10 个 tick 一个点**（该 10 tick 结束时的成交价，1800 tick/天 → 180 点/天），
  下方**每 10 个 tick 一根成交量柱**（与折线点一一对应），未交易的未来时段用淡色遮罩区分。详见 [docs/UI.md](docs/UI.md)。

## 环境说明

项目原本依赖 IntelliJ 里指向另一个项目（`VedioGen/modules/.venv`）的解释器。
`scripts/bootstrap_venv.ps1` 会优先联网安装 `requirements.txt`；若当前机器无外网，
则从该已有环境离线拷贝依赖到本项目 `.venv`，保证项目自身可独立运行。
数据抓取依赖（akshare）见 `requirements-data.txt`，仅刷新历史行情时需要。
