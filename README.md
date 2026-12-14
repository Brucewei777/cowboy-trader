# Cowboy —— A 股「操盘手」模拟交易游戏

单机模拟交易游戏：玩家在一个由 5 万个 AI 账户构成的限价订单簿市场里交易单只股票（600778），
用 PySide6 展示分时图、K 线、五档盘口和资产。

> 状态：**V2 核心已就绪，进入 UI/性能阶段**。
> - 升级前分析：[docs/PROJECT_ANALYSIS.md](docs/PROJECT_ANALYSIS.md)
> - 升级计划与进度：[docs/UPGRADE_PLAN.md](docs/UPGRADE_PLAN.md)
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
..\.venv\Scripts\python.exe ..\scripts\run_sim.py --days 3
```

输出每天的：开盘/最高/最低/收盘、涨跌幅、振幅、成交笔数/股数/金额、换手率、
货币与股票守恒、负值账户、盘口挂单量。调参时可用 `--accounts-per-tick`、`--cash-unit`、
`--size-pct-base` 等覆盖 `MarketConfig` 字段。

## 测试

```powershell
.venv\Scripts\python.exe -m pytest
```

覆盖：撮合价格-时间优先/部分成交/多档穿价/撤单/盘口排序；账户冻结/成交/撤单/T+1；
随机长序列下的货币与股票守恒；5 万账户市场初始化；UI 相关接口兼容。

## 目录

```
src/                运行代码
  config.py         所有可调参数（唯一配置入口）
  DealMaker.py      限价订单簿 + 撮合引擎（价格由订单流产生）
  TradingAccount.py 账户账务（冻结/成交/撤单/日结，单一事实源）
  TradingModel.py   AI 订单流（主动/被动、方向、数量、报价）
  Market.py         市场（5 万账户、按天建市、AI 驱动、存档）
  MainUI.py         PySide6 界面（V2 UI 重写中）
  Tools.py          Decimal / 交易日工具
  original_data.pkl 600778 的 60 根日 K（2025-10-16 ~ 2026-01-09）
tests/              pytest 回归测试
scripts/            bootstrap_venv.ps1（环境）、run_sim.py（模拟/调参）、capture_ui.py（UI 冒烟+截图）
docs/               分析报告、升级计划、UI 截图
analysis/           升级前的缺陷复现脚本与独立审计报告（历史证据，可删）
legacy/             V1 原代码归档；src 中原型文件说明
```

## 关键设计（V2）

- **价格完全由买卖压力产生**：AI 一部分下「主动单」（穿价限价单）吃盘口，一部分下「被动单」排队；
  引擎按价格-时间优先撮合，最后一笔成交价即最新价。没有外力直接改价。
- **账务单一事实源**：下单冻结 / 成交 / 撤单 / 日结 四个动作更新资金与持仓，
  订单簿与账户不允许各自为政；货币与股票守恒由测试保证。
- **收盘顺序**：先撤掉全部委托释放冻结，再做 T+1 日结（修复 V1 的结算顺序 bug）。
- **规模校准**：AI 现金与流通市值 1:1 左右、单笔仓位为组合价值的千分之几，
  日换手率约 2%，日内振幅 2%~5%。

## 环境说明

项目原本依赖 IntelliJ 里指向另一个项目（`VedioGen/modules/.venv`）的解释器。
`scripts/bootstrap_venv.ps1` 会优先联网安装 `requirements.txt`；若当前机器无外网，
则从该已有环境离线拷贝依赖到本项目 `.venv`，保证项目自身可独立运行。
数据抓取依赖（akshare）见 `requirements-data.txt`，仅刷新历史行情时需要。
