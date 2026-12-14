# Cowboy 项目分析报告（升级前基线）

> 分析时间：2026-12-14　分析对象：`C:\private\Work\Cowboy`
> 结论先行：**项目能跑起来，但模拟市场的核心机制是坏的**——价格在整场游戏里永远不动，撮合/账户记账有会「凭空消失股票」的严重 bug，存档续玩、换日、K 线单位也都是断的。要做升级，建议先修核心 + 补测试，再谈玩法。

---

## 1. 项目是什么

一个单机 A 股「操盘手」模拟游戏（窗口标题 `操盘手V1.5`）：玩家扮演一个手握 1 亿股 + 5000 万现金的大户，在一个由 5 万个 AI 账户构成的撮合市场里，对单只股票 **600778** 手动挂买卖单，一个「交易日」压缩到现实 2 分钟，连续玩 30 个交易日。

技术栈：Python 3.13 + PySide6 6.10.1（GUI）+ matplotlib 3.10.8 / mplfinance（分时图、K 线）+ pandas / numpy / scipy（数据、Pareto 分布）。

### 模块与数据流

```
MainUI.py（PySide6 窗口，唯一入口）
  ├── 左：日内分时图（matplotlib）+ 日 K 线（mplfinance，红涨绿跌）
  ├── 右：五档盘口 / 统计 / 资产 / 买卖单输入 + 「开始交易」按钮
  └── 每 800ms QTimer → refresh_data()
        │
        ├── ShareMarket（Market.py）      账户池、日期、每天重建撮合引擎、驱动 AI
        │     ├── StockMatchingEngine（DealMaker.py）  限价订单簿 + 价格-时间优先撮合 + 盘口/行情快照
        │     ├── TradingAccount × 50,000（TradingAccount.py）  资金/持仓/冻结/买卖/AI 下单
        │     └── TradingModel（TradingModel.py）  按财富分层随机决定 BUY/HOLD/SELL
        ├── 数据：original_data.pkl（600778 60 根日 K，2025-10-16 ~ 2026-01-09）
        │        running_data.pkl（61 根，多出的 1 根是程序自己追加的模拟日）
        └── Tools.py（Decimal 取整、生成日期）
```

### 目前的反推游戏规则

| 规则 | 代码位置 | 现状 |
|---|---|---|
| 玩家初始资金/持仓 | `Market.py:59-61` | 现金 5000 万 + 可交易 1 亿股 |
| AI 账户数 | `Market.py:40,127-161` | 50,000 个（含玩家）；其中 25,000 个 0 持股 |
| 持仓分布 | `Market.py:130-148` | Pareto(α=2.5) 分配 2 亿股 |
| 现金分布 | `Market.py:33-35,150-156` | 分 6 档，总额约 1,640 亿 |
| 一天多长 | `DealMaker.py:67`（UI 覆盖 `MainUI.py:318`） | **现实 2 分钟**（注释写的是 60 分钟） |
| 总天数 | `Market.py:62` + `MainUI.py:49-50` | 日期数组 30 天（`days_limit=60` 未被使用） |
| AI 决策频率 | `Market.py:165-168` | 每 tick 随机 3 个账户，每次按财富分层概率选 BUY/HOLD/SELL |
| 玩家操作 | `MainUI.py:499-523` | 只能下限价单；无撤单、无委托/成交/持仓列表 |
| 收盘 | `Market.py:110-115` | 资金/股票结算 + 清空订单簿 |

---

## 2. 能不能跑？怎么跑？

能跑，但**项目自己不带环境**：系统默认 `python` 缺少 PySide6/matplotlib/mplfinance/akshare。真正能跑的只有 IntelliJ 里配置的 `Python 3.13 (modules)`，实际指向另一个项目 `VedioGen\modules\.venv`：

```
C:\Users\bruce\IdeaProjects\VedioGen\modules\.venv\Scripts\python.exe
  Python 3.13.0 · PySide6 6.10.1 · matplotlib 3.10.8 · pandas 2.3.3 · numpy 2.5.3 · scipy 1.18.0 · akshare 1.17.96
```

启动方式（`cd` 到 `src`，因为所有 pkl/csv 都是相对路径）：

```powershell
cd C:\private\Work\Cowboy\src
& 'C:\Users\bruce\IdeaProjects\VedioGen\modules\.venv\Scripts\python.exe' MainUI.py
```

实测（离屏 Qt 渲染，`QT_QPA_PLATFORM=offscreen`）窗口可以正常创建，初始化 5 万账户约 1.3 秒，单次 `refresh_data` 约 254ms（定时器 800ms，暂不会堆积）。当前界面见 `../analysis/probe/ui_current.png`（离屏无中文字体，文字显示为方框，实机正常）。

> 隐藏依赖：`.idea/workspace.xml` 里有 `C:/Users/bruce/IdeaProjects/Cowboy/src/Main.java`，`Cowboy.iml` 里引用 `../SourceCodeScanner`——说明本目录是从 `C:\Users\bruce\IdeaProjects\Cowboy` 拷过来的，`.idea`/`.iml`/`.gitignore`/`Main.java` 都是 IDE 遗留，与 Python 项目无关。

---

## 3. 实测数据（关键指标）

| 指标 | 实测值 | 含义 |
|---|---|---|
| 5 万账户初始化 | 1.3 s | 可接受 |
| 单次 UI 刷新 | 235 ~ 278 ms（中位 253） | 800ms 定时器能撑住，但每 tick 全量重绘很浪费 |
| 一个 UI 交易日（150 tick）耗时 | 39.3 s | 游戏里 2 分钟一天 |
| 全市场货币合计 | ≈ 1,640 ~ 1,677 亿元 | AI 现金 |
| 全市场股票合计 | ≈ 3.0 亿股（实际 299,993,200~299,995,100） | 比 3 亿少 4,900~10,800 股，见缺陷 #7 |
| 现金 / 股票市值(@7.05) | **77 ~ 79 倍** | 钱远多于股票，一旦 AI 用市价单价格会瞬间飞 |
| 300 个 tick 后价格变动次数 | **0 / 300** | 价格被钉死在开盘价 7.05 |
| 一个 UI 交易日的成交 | 9 笔 / 17,200 股 | 换手率 **0.0055%**，市场基本不动 |
| 一个 UI 交易日的挂单量 | 买 1,020 万股 vs 卖 6.08 万股 | 买卖盘失衡约 168 : 1 |
| 300 tick 内股票合计变化 | −1,900 股 | **股票凭空消失**（#2） |
| 收盘后 `freeze_stock < 0` 的账户 | 31 ~ 59 个 | 结算顺序错误（#3） |
| 日内分时图数据点 | 1 个（`time_array` 长度 1） | 分时图实际是空的 / 一个点 |
| 30 个交易日后 | 第 31 天 `IndexError: list index out of range` | 游戏硬崩（#15） |

---

## 4. 缺陷清单

严重度：P0 = 玩法/账务直接失效；P1 = 功能明显坏了；P2 = 体验/工程问题。

### P0 撮合与账务

**#1 主动单穿多档时剩余量算错，剩余股数被直接丢弃**（`DealMaker.py:138`、`DealMaker.py:154`）
`quantity -= sum(t['qty'] for t in trades[-len(trades):])` 中 `trades[-len(trades):]` 就是整个列表，每穿一档都会把**之前所有成交**再减一次。
实测：3 档被动买盘各 30 股，主动卖 100 股 → 只成交 70 股，剩余 30 股既没成交也没挂进卖盘（`asks` 为空），订单对象仍显示剩余 30 但永远找不到。
后果：这部分冻结的资金（买单）或股票（卖单）永远不会退回——买单的 `freeze_cash`、卖单的 `freeze_stock` 成了死钱/死股。

**#2 被动卖单成交时 `tradable_stocks` 被重复扣减 → 股票凭空消失**（`DealMaker.py:197` 对照 `TradingAccount.py:126`）
卖单挂出时 `sell()` 已经 `tradable_stocks -= quantity`；成交时 `_match_price_level` 又对被动卖方执行一次 `tradable_stocks -= trade_qty`。
实测：卖方 1000 股挂卖 100 股（tradable 900、冻结 100），买方吃单后卖方 `tradable=800`，总持仓从 900 变成 800——**100 股凭空消失**。300 tick 实测全市场少 1,900 股即来自此路径。

**#3 收盘结算顺序错误 → 持仓多算、`freeze_stock` 变负数**（`Market.py:110-115`）
`close_market()` 先对所有账户 `settle_accounts()`（`tradable += untradable + freeze_stock` 后把 `freeze_stock` 清零），再 `engine.settlement()` 对挂着的卖单再次 `tradable += qty; freeze_stock -= qty`。
实测：卖方结算后 `tradable=1100`（应 1000）、`freeze_stock=-100`。**玩家只要挂出卖单不成交，每收盘一次就会「白得」一批股票**（UI 的「股票总量」= tradable+untradable，会持续变大）。

**#4 价格永远不动（模拟市场机制失效）**
AI 买单报价恒为 `current_price − random(0~0.05)`（`TradingAccount.py:180-182`），卖单恒为 `current_price + random(0~0.05)`（`TradingAccount.py:193-195`），而 `current_price` 只在成交时变成被动方价格（`DealMaker.py:133,149`）。
可以数学证明：设挂单时价格为 C，双方都不报价跨过 C，则对手价 ≤ C − δ 或 ≥ C + δ，交叉只在 δ 全为 0 时成立；而一旦成交，成交价又等于 C，所以 **C 永远不变**。实测 300 tick / 150 tick 价格变动次数都是 0，最高=最低=收盘=开盘=7.05。
后果：玩家唯一能做的就是把价格买上去，然后只能亏着卖（买一始终低于现价），**游戏没有可盈利的策略**。

**#5 AI 下单量纲/规模失衡**
`TradingAccount.py:184`：`invest = cash * risk / 500 / price`，随后 `buy()` 又 `quantity *= 100`（`TradingAccount.py:66`）→ 单笔买入占账户现金 `risk/5`（20%~100%）；卖出同理（`TradingAccount.py:196`）。
配合 1,640 亿 AI 现金 vs 21 亿股票市值（77 倍），买盘挂单一天能堆到 1,020 万股，而卖盘只有 6 万股。AI 一旦改成市价单，价格会失控。

**#6 AI 卖出 0 股也算「卖出成功」**（`TradingAccount.py:112-143`、`TradingAccount.py:196`）
`invest = int(tradable * risk / 500)`，对 0 持仓/小持仓账户为 0，`sell(0, ...)` 仍打印「卖出成功：0 股」并写一条 0 股成交记录，污染历史；`buy` 同样会下 0 股单。

**#7 AI 账户生成有 off-by-one 与规模不匹配**（`Market.py:127-161`）
- `num_investors = 25000` 但创建了 49,999 个 AI 账户 → **50% 账户 0 持股**，只能一路买；
- `for i in range(1, amount)` 从 1 开始，Pareto 数组第 0 个账户的持股被整份丢弃（实测总股本比 3 亿少 4,900~10,800 股）；
- 循环里 `amount=50000` 只创建 49,999 个账户。

**#8 结算/冻结缺少撤回通道**
- `cancel_order`（`DealMaker.py:213-235`）不通知账户退冻结，且 UI 根本没有撤单入口；
- 被 #1 丢弃的剩余单不会在 `settlement()` 里退回（`settlement` 只遍历订单簿）；
- 玩家无法撤单，只能等收盘（而收盘结算本身还有 #3 的 bug）。

### P1 游戏流程 / 存档 / 数据

**#9 一天只有 2 分钟**：`StockMatchingEngine.time_span = 2`（`DealMaker.py:67`）被 UI 直接读走（`MainUI.py:318`），UI 里先写的 60（`MainUI.py:58`）立刻被覆盖。注释和实际行为矛盾。

**#10 换日后 `start_time` 不重置 → 连续跳日**（`MainUI.py:484-494`）
换日逻辑只 `date_index += 1`，不重置 `self.start_time`。实测：不点「开始交易」的情况下连续调用 `refresh_data()`，date_index 从 0 → 1 → 2 → 3，K 线一天天往前长。

**#11 30 天后硬崩**（`Market.py:62`、`MainUI.py:341`）
`date_array` 只有 30 项，`date_index` 无上限检查；第 31 天的 `_update_kline` 抛 `IndexError: list index out of range`，被 `refresh_data` 的 `except` 接住弹「获取数据失败」。没有游戏结束、没有成绩单。

**#12 存档/续玩是坏的**
- UI 的 `closeEvent`（`MainUI.py:543-568`）从不调用 `Market.destroy_market()`（`Market.py:171-188`），所以 `config.pkl` / `accounts.pkl` **从来没被写过**（目录里也没有这两个文件）；
- `_load_saved_data`（`Market.py:66-84`）在只有 `accounts.pkl` 没有 `config.pkl` 时会因 `master_id` 未定义而 `NameError`；
- 续玩路径 `_initialize_data`（`MainUI.py:302-318`）读到 `running_data.pkl` 后赋给的是局部变量 `kline_df`，`self.recent_kline` 仍是 `None`，下一步 `select_dtypes` 直接 `AttributeError`（已实测）。

**#13 退出时保存逻辑是反的**（`MainUI.py:553-559`）
`keys = trades[0].keys()` 在没有任何成交时直接 IndexError（实测打印「保存失败: list index out of range」）；有成交时 `if not keys:` 为 False，反而**不写 CSV**；真正写的只有 `running_data.pkl`，随后还无条件打印「写入 CSV 完成」。`src/data.csv` 是旧版本残留（`trade_0` 重复、`buy_id == sell_id`）。

**#14 K 线单位/字段不一致**（`MainUI.py:337-376`、`DealMaker.py:274-284`）
程序自己追加的模拟日 K 线里：
- `涨跌幅` 存的是**小数比例**（0.0），历史数据是**百分数**（4.75）；
- `Volume` 存的是**股**（3,826,800），历史是**手**（254,709）；
- `振幅` 恒为 0，`换手率` 是比例（0.012）而历史是百分数（8.18）；
- `股票代码` 写死成 `'600788'`（错别字，历史是 600778）。
`running_data.pkl` 里已经有这样一根脏数据。

**#15 日内分时图实际没有数据**（`DealMaker.py:87-93,254-272`、`MainUI.py:396-398`）
`_init_intraday_time_array` 用 `range(1, time_span)` → `time_span=2` 时只有 1 个时间点；`get_intra_day_price` 每分钟才追加一个点；开盘前 `time_difference is None` 时用的是写死的 `2026-01-11 09:30`，会被 UI 的「今天」过滤掉。实测分时 DataFrame 只有 1 行，截图里是空图、x 轴全是 09:30。

**#16 五档盘口/统计面板在空订单簿时不刷新**（`MainUI.py:439-482`）
`stats_labels` 与盘口表格都在 `if not snapshot.empty:` 里，开盘没有挂单时面板一直是 `--`（实测）。另外 `市盈率`、`开盘` 两个标签代码里从未赋值，永远 `--`；`昨收` 实际显示的是「今日开盘」；`涨跌幅` 用 `:.2f` 显示成 0.00 但没有 `%` 且是比例。
`_get_top_bids/_get_top_asks`（`DealMaker.py:106-112`）按字典插入顺序返回，不是价格排序（`get_orderbook()` 实测返回 7.00、7.04、7.02），目前 UI 没用到，但以后接盘口会踩雷。

**#17 玩家输入价格留空会抛异常**（`MainUI.py:502,515`）
`Decimal(self.price_edit.text())` 在空字符串时抛 `InvalidOperation`（已实测），没有校验/兜底。

**#18 游戏信息缺失**
界面上看不到：第几天/还剩几天、当日成交量、委托列表、成交明细、持仓明细、收益率/回撤、游戏结束成绩。玩家无法判断自己在干什么。

### P2 工程卫生

**#19 环境不可复现**：无 `requirements.txt`、无 `.venv`、无 README；依赖挂在另一个项目 `VedioGen\modules\.venv` 上。
**#20 没有版本管理**：不是 git 仓库；`.gitignore` 是 Java/IDE 模板；`Cowboy.iml` 是 `JAVA_MODULE` 却挂着 Python SDK；`Main.java`、`ui_main.py`、`UI_design.ui` 都无引用。
**#21 8 个原型/废弃文件混在 `src`**：`CoreBusiness.py`（polygon API）、`CoreBusiness_core.py`（yfinance）、`PanKou_five.py`（akshare 实时盘口）、`test.py`、`test_intraday_alin.py`、`test_k_line.py`（akshare 联网）、`ui_main.py`、`UI_design.ui`。
**#22 零测试、零日志**：全程 `print`（含大量「卖出成功：0 股」、单独一行的 `0`），异常靠 `QMessageBox` 弹窗；没有任何守恒/撮合断言。
**#23 类型混用**：Decimal / float / numpy.int64 / str 混用（账户 `tradable_stocks` 会拿到 `numpy.int64`，`TradingAccount.initial_capital` 里写死 7.22）；金额用 Decimal 但手续费/印花税完全不存在。
**#24 死代码**：`Market.refresh_timer`、`TradingModel` 注释掉的方法、`Order.__lt__`、`_get_top_bids/_get_top_asks`、`days_limit/day_index`、`ui_main.py/UI_design.ui`。
**#25 数据只有一只股票 60 根日 K**，且是 2025-10 至 2026-01 的历史数据；游戏日历从 2026-01-10 开始按**自然日**（含周末）排 30 天，与系统时间 2026-12-14 完全脱节。

---

## 5. 根因总结

1. **模拟市场的价格发现机制没有设计**：AI 只会在现价两侧挂被动单，没有任何主动单/做市商/价格冲击模型 → 价格恒定，交易量趋近 0。
2. **撮合与账户记账两套状态各自更新、没有单一事实源**：引擎匹配时改账户、账户下单时也改账户，重复扣减/漏退款；没有「订单—成交—账户」闭环。
3. **结算靠调用顺序的巧合**：`settle_accounts` 与 `engine.settlement` 谁先谁后决定对错，没有不变量/测试保护。
4. **UI 与领域模型耦合**：UI 直接读 `engine.intraday_kline`、自己拼 K 线、自己算单位，导致单位/字段错乱；刷新是「全量重画」。
5. **工程基线缺失**：无环境声明、无测试、无版本管理，任何改动都无法回归验证——这是为什么这些 bug 一直留着。

---

## 6. 升级建议（分阶段）

> 原则：先把「能验证的正确性」建立起来，再谈好玩。否则新玩法叠加在错误账务上，会越改越乱。

**阶段 0：工程基线（半天）**
- 建独立 `.venv` + `requirements.txt` + `README.md` + `git init`；
- 目录整理：`src/` 拆成 `cowboy/{core,market,ui,data}` 包；原型文件移到 `legacy/`；
- 加 `pytest`、日志（logging）、统一异常处理。

**阶段 1：修正核心（1~2 天）**
- 重写 `StockMatchingEngine` 撮合：价格-时间优先、部分成交、撤单退款、剩余量正确、成交记录唯一；
- 账户记账单一入口：下单/成交/撤单/收盘四个事件的资金与持仓变动，全部有对应关系；
- 结算：先引擎后账户，或直接由引擎统一结算；保证收盘后 `freeze_* == 0`；
- **不变量测试**：任意随机操作序列后 货币守恒、股票守恒、无负值、订单簿与账户一致；
- 修 UI 层已知 bug（输入校验、面板刷新条件、单位统一、存档续玩、30 天边界）。

**阶段 2：让市场活起来（2~3 天，需先定玩法方向）**
- 引入能产生价格变化的机制（三选一或混合）：
  a) AI 加入市价单/主动单 + 订单流冲击；
  b) 做市商连续报价，库存驱动价格；
  c) 用历史行情或随机游走给出「公允价」，玩家与 AI 订单在公允价附近成交并产生冲击；
- 调整 AI 规模（账户数、现金/持股比例、单笔下单比例）让换手率落在合理区间（比如日换手 1%~5%）；
- 加涨跌停、最小变动价位、手续费/印花税、T+1 严格化。

**阶段 3：玩法与 UI（2~3 天）**
- 玩家侧：委托/撤单、成交明细、持仓（含成本价/浮盈）、当日/累计收益、最大回撤；
- 游戏侧：天数/剩余时间/结束结算与评分、存档续玩；
- UI 侧：分时图/盘口/成交明细、性能优化（pyqtgraph 或增量重绘），布局参考已有的 `UI_design.ui`。

**阶段 4：数据与交付（1 天）**
- akshare 拉取 + 本地缓存 + 内置离线数据；多股票/自选股（可选）；打包与使用说明。

---

## 7. 待你确认的问题

1. **升级方向**：修 bug 让现有玩法跑通 / V2 玩法升级 / 纯工程重构 / 分阶段全做？
2. **价格怎么产生**：AI 主动单与做市商 / 历史行情或随机游走锚定 / 混合？
3. **范围**：仍然只做 600778 单只股票，还是要多股票/自选股？
4. **规模**：保留 5 万 AI 账户，还是缩小到几千个（更快、更好调参、更好理解）？
5. **环境**：是否为项目建独立 `.venv`（推荐），还是继续用现在那个 `VedioGen` 的 venv？
6. **允许改动幅度**：可以在现有文件上打补丁，还是允许我重构目录/重写核心模块？
7. **游戏参数**：一天现实时长、总天数、玩家初始资金/持仓、是否加手续费/涨跌停/T+1/评分排名——想保留哪些？
8. **存档**：是否需要「关掉再打开继续玩」？

---

## 附录：本次分析用的验证脚本与产物

- `analysis/probe/probe_engine.py`：撮合/账务最小复现场景（#1 #2 #3 #6）
- `analysis/probe/probe_market.py`：5 万账户全市场一天（守恒性、负数、价格路径、时间轴、单位）
- `analysis/probe/probe_ui.py` / `probe_ui2.py`：离屏 GUI 启动、刷新链路、换日、30 天边界、面板刷新
- `analysis/probe/probe_perf.py`：刷新耗时、一天成交/换手/挂单失衡
- `analysis/probe/probe_shot.py` + `analysis/probe/ui_current.png`：当前界面截图
- 运行解释器：`C:\Users\bruce\IdeaProjects\VedioGen\modules\.venv\Scripts\python.exe`
