# Cowboy V2 升级计划

> 依据：[PROJECT_ANALYSIS.md](PROJECT_ANALYSIS.md) 的 25 条缺陷 + 2026-12-14 与用户确认的决策。

## 一、已确认的方向

| 决策项 | 结论 |
|---|---|
| 升级方式 | **分阶段**：先修核心 + 补测试，再做玩法/UI，最后性能与体验 |
| 价格机制 | **价格完全由买卖压力决定**：AI 一部分下「主动单」（穿价限价单）吃掉盘口，成交价推动现价；另一部分下「被动单」排队；不引入外力直接改价 |
| 范围/规模 | 单只股票 **600778**，保留 **5 万个 AI 账户** |
| 玩法要素 | 本阶段优先 **核心正确性 + 性能优化**；手续费/涨跌停/评分/存档等后续再议 |
| 工程基线 | 建**项目独立 `.venv`** + `requirements.txt`，允许重构目录 |
| 运行环境 | 本机无外网：`.venv` 用离线自举脚本从现有环境拷贝依赖；联网机器可直接 `pip install -r requirements.txt` |

## 二、目标与非目标

**目标**
1. 撮合、账户记账、收盘结算在任意随机操作序列下满足守恒（货币/股票不凭空产生或消失，不出现负数）。
2. 价格由订单流产生并会动：日换手率落在 **1%~5%**，日内有明显涨跌，不再锁死。
3. 游戏流程完整：玩家可下单、撤单、看委托/成交/持仓、按天推进到结束、有结算成绩、可存档续玩。
4. 工程可维护：模块边界清晰、参数集中在 `config.py`、有 pytest 回归测试、有可复现的模拟脚本。
5. UI 流畅：刷新开销明显低于 800ms tick，图表不再每 tick 全量重删重画。

**非目标（本版不做）**
- 多股票/自选股、真实联网行情（保留 akshare 刷新脚本作为可选工具）。
- 手续费/印花税/涨跌停/T+1 之外的 A 股细则（先留接口，默认关闭/简化）。
- 联机、排行榜、AI 训练。

## 三、目标结构

```
src/
  config.py          所有可调参数（dataclass）；市场/账户/AI 的唯一配置入口
  DealMaker.py       重写：Order、订单簿、撮合、行情统计、日内序列、结算
  TradingAccount.py  重写：单一入口的冻结/成交/撤单/日结账务，含不变量断言
  TradingModel.py    重写：订单流 AI（主动/被动、方向、数量、报价）
  Market.py          重写：账户池、按天建市、AI 驱动、存档（save/load）
  Tools.py           日期（交易日）、Decimal、格式化
  MainUI.py          重写（阶段 3）：拆分「图表组件 / 面板 / 控制器」
tests/
  test_orderbook.py  价格-时间优先、部分成交、穿价、撤单、盘口
  test_account.py    冻结/成交/撤单/日结、无负值
  test_market.py     守恒（随机长序列）、换日、存档
  test_ai.py         AI 参数合法、订单量纲、价格可动（统计断言）
scripts/
  bootstrap_venv.ps1 环境自举（已存在）
  run_sim.py         无界面跑 N 天并打印行情/换手/守恒报告（调参用）
  capture_ui.py      离屏截图/冒烟测试
```

## 四、账务模型（单一事实源）

账户字段：

| 字段 | 含义 |
|---|---|
| `cash` | 可用资金 |
| `freeze_cash` | 未成交买单占用资金 |
| `tradable_stocks` | 可卖股票（T+1 已解禁） |
| `untradable_stocks` | 当日买入、次日才可卖 |
| `freeze_stock` | 未成交卖单占用的股票（已从 tradable 扣除） |

所有变动只发生在 5 个动作里（引擎与账户的唯一接口）：

1. **下单冻结**：`cash -= qty*price; freeze_cash += qty*price`（买，价格取限价，保证最坏情况够钱）；`tradable -= qty; freeze_stock += qty`（卖）。
2. **成交**（买卖双方都调用）：
   - 买方：`freeze_cash -= qty*limit_price; cash += qty*(limit_price-fill_price); untradable_stocks += qty`
   - 卖方：`freeze_stock -= qty; cash += qty*fill_price`
3. **撤单**：买方 `freeze_cash -= remain*price; cash += remain*price`；卖方 `freeze_stock -= remain; tradable += remain`
4. **日结**：先撤掉当日所有未成交委托（同 3），再 `tradable += untradable; untradable = 0`
5. **统计**：`total_stocks = tradable + untradable + freeze_stock`

不变量（测试断言，每个交易日收盘后必须成立）：
- `cash >= 0`、`freeze_cash >= 0`、`tradable/untradable/freeze_stock >= 0`
- `freeze_cash == 0`、`freeze_stock == 0`（委托全部撤净后）
- 全市场 `sum(cash)+sum(freeze_cash)` 在任意成交序列后不变
- 全市场 `sum(tradable+untradable+freeze_stock)` 只在「买卖成交」时买方 +qty/卖方 −qty，总量不变
- 订单簿里每个 order 的 `remaining` 与账户冻结金额/股数一一对应

## 五、订单流与价格机制

### 5.1 订单
- 引擎只接受**限价单**：「主动」与「被动」由价格是否穿价决定，不引入市价单的复杂冻结问题。
- 主动买 = 限价 ≥ 卖一价（成交价从卖一逐档吃）；主动卖 = 限价 ≤ 买一价。
- 剩余未成交部分**挂回订单簿**（绝不丢弃）；玩家可撤单。
- 撤单/收盘统一释放冻结，不会出现死钱死股。

### 5.2 AI 每 tick 行为（`TradingModel`）
1. 市场每 tick 采样 `accounts_per_tick`（默认 200）个账户；
2. 用「财富分层 + 当日趋势/情绪」决定方向概率：基础 `P(买)/P(卖)/P(不操作)`，叠加动量项（近 N 笔成交涨则买概率↑、跌则卖概率↑）；
3. 决定**主动/被动**：`p_aggressive`（默认 0.5）；
   - 主动：买价 = 卖一 + 0~2 个 tick；卖价 = 买一 − 0~2 个 tick；盘口空则用现价 ± 若干 tick；
   - 被动：买价 = 现价 − 1~3 tick；卖价 = 现价 + 1~3 tick；
4. 决定数量：买单不超过现金的 `size_pct`，卖单不超过可卖持仓的 `size_pct`，按 100 股取整、最少 1 手；
5. 引擎撮合 → 成交价更新 `current_price`，产生分时/K 线/盘口。
6. 可选价格锚：`anchor = 当日开盘价`，价格偏离锚超过阈值时反向交易概率提高（这是**行为**，不是外力改价），防止单边失控。

### 5.3 规模校准（关键）
旧版的问题：AI 现金约 1,640 亿 vs 流通市值约 21 亿（77 倍）、单笔吃掉 20%~100% 现金。新版：
- 现金档位保留原分布形状，但总现金与流通市值大致同量级（先按 1:1 目标调）；
- 单笔仓位改为现金的 **0.3%~2%**（按风险偏好分档），卖单同理按持仓比例；
- 用 `scripts/run_sim.py` 实测「日成交额 / 流通市值」校准到 **1%~5%**，价格日振幅 1%~5%。

## 六、阶段与验收

### 阶段 0：工程基线（已完成）
- [x] git 仓库 + 基线提交（可回退）
- [x] `.gitignore` / `requirements.txt` / `requirements-data.txt` / `pytest.ini` / `README.md`
- [x] `scripts/bootstrap_venv.ps1`（联网安装 + 无网离线自举）
- [x] 原型/IDE 残留归档说明（`legacy/README.md`）；V1 代码归档到 `legacy/v1/`
- [x] `.venv` 可用（离线自举：PySide6 6.10.1 / matplotlib 3.10.8 / pandas 2.3.3 / numpy 2.3.4 / scipy 1.16.3 / pytest 9.1.1）

**验收结果**：`.venv\Scripts\python.exe -c "import PySide6, matplotlib, mplfinance, pandas, numpy, scipy, pytest"` 通过；
`git log` 有基线提交。注意：本机无外网，`.venv` 由离线方式自举；联网机器可直接 `pip install -r requirements.txt`。

### 阶段 1：核心正确性（已完成）
- [x] `config.py`、重写 `DealMaker.py` / `TradingAccount.py` / `TradingModel.py` / `Market.py` / `Tools.py`
- [x] 撮合：价格-时间优先、部分成交、多档穿价、撤单、盘口有序、成交记录唯一
- [x] 账务：5 个动作 + 不变量；收盘先撤单再日结
- [x] 订单流 AI + 价格可动
- [x] `tests/`：25 个用例（含随机长序列守恒）
- [x] `scripts/run_sim.py`：跑 30 天输出价格/成交/换手/守恒报告

**阶段 1 实测结果（5 万 AI 账户 + 玩家，默认参数）**

| 指标 | V1（升级前） | V2（现在） |
|---|---|---|
| 价格变动次数（一天） | **0 / 150** | **127~142 / 150** |
| 日换手率 | 0.0055% | **1.8%~2.5%** |
| 日内振幅 | 0 | 2%~5% |
| 一周涨跌 | 0 | 有涨有跌（+0.9%、+1.1%、+1.0%、+0.8%、−0.8%） |
| 每 tick AI 决策 | 3 个账户 | 1500 个账户 |
| 每 10 万账户初始化 | 1.3 s | 1.0 s |
| 单日模拟耗时（无界面） | — | 3.5~3.9 s |
| 货币守恒 | 0 误差 | 0 误差（30 天累计 0） |
| 股票守恒 | 每天 −1,000~−2,000 股 | 0（30 天累计 0） |
| 负数账户 / 收盘冻结 | 31~67 个负 freeze_stock | 0 / 0 |
| 5 万账户 0 持股 | 25,000 个 | 0 个 |
| 主动单剩余被丢弃 | 每次穿多档都丢 | 剩余一律挂回订单簿 |

**验收**：`pytest` 25/25 全绿；30 天模拟货币/股票守恒误差 0、无负值账户、收盘冻结全为 0；
日换手率在目标区间；旧 UI 能启动（已用离屏截图验证，见 `docs/ui_v2.png`）。


### 阶段 2：UI 重写与性能（下次）
- 图表：pyqtgraph 或 mplfinance 增量更新；分时图真实时间轴（60 分钟一天可配）
- 面板：委托/撤单、成交明细、持仓（成本/浮盈）、当日/累计收益、天数
- 修复旧 UI 全部问题（输入校验、面板刷新条件、单位、续玩、结束流程）

### 阶段 3：玩法收尾（待定）
- 评分/结算报告、存档续玩、可选手续费/涨跌停、多股票（按需）

## 七、风险与对策

| 风险 | 对策 |
|---|---|
| 订单流参数不受控 → 价格飞天或死水 | `config.py` 集中参数 + `run_sim.py` 网格校准 + 价格锚行为项 + 可开关的涨跌停/价格带 |
| 5 万账户 + 200/tick 的性能 | 账户用 `__slots__`、订单簿按价格档聚合、AI 决策纯标量运算；UI 刷新与模拟解耦（每 tick 只算一次） |
| 旧 UI 与新核心接口不兼容 | 本阶段保留旧接口名（`build_market/run_market/close_market/get_snapshot/get_intra_day_price/trades/current_price/intraday_kline`），UI 改动最小化 |
| 无外网无法安装依赖 | `bootstrap_venv.ps1` 离线自举；`requirements.txt` 固定版本，换联网机器可标准安装 |
