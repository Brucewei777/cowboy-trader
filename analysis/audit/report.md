# Cowboy 模拟撮合交易项目 核心正确性审计报告

- 审计对象：`C:\private\Work\Cowboy`，源码 `C:\private\Work\Cowboy\src`
- 审计日期：2026-12-14
- 解释器：`C:\Users\bruce\IdeaProjects\VedioGen\modules\.venv\Scripts\python.exe`（Python 3.13.0 / PySide6 6.10.1 / pandas 2.3.3 / numpy 2.3.4）
- 审计脚本与日志：`C:\private\Work\Cowboy\_audit\`（只写此目录；**未修改任何源码**）
- 未运行 `MainUI.py`；未 pip install；未联网。需要 Qt 的脚本均设置 `QT_QPA_PLATFORM=offscreen` 并先创建 `QApplication([])`；全市场脚本用 `ShareMarket`/`run_market()` 直接驱动，未启动 QTimer。
- 全市场随机种子：`random.seed(20261214)`、`np.random.seed(20261214)`；每天跑 300 次 `run_market()`（真实 UI 在 800ms 定时器、2 分钟一天下约 150 次，这里故意跑得更多）。

---

## 0. 结论速览

| # | 你怀疑的问题 | 判定 | 一句话结论 | 证据 |
|---|---|---|---|---|
| 1 | `add_limit_order` 剩余量算错导致主动单丢失 | **确认（且比预期更严重）** | 3 档被动买单 30/30/30、主动卖 100@6.90：实际只成交 70 股（正确应 90），**30 股既未成交也未挂单**；真实玩家单 10 万股 @7.30 只成交 68,400，**31,600 股对应的 230,680 元冻结资金永久锁死** | `s01` A/B/H/J |
| 2 | 被动卖单成交时 `tradable_stocks` 被重复扣减 | **确认** | 1000 股账户挂卖 500 股、全部被动成交后 `tradable=0/freeze=0`（正确应为 500/0），**500 股凭空消失**；全市场 3 天分别为 **-0 / -1,600 / -1,100 股**，与“主动买单成交量”精确相等 | `s02` A；`s05` |
| 3 | `close_market()` 先 settle 后 settlement 导致 tradable 多计、freeze_stock 变负 | **确认** | 1000 股账户卖单 500 股未成交，收盘后 `tradable=1500、freeze_stock=-500`（正确 1000/0）；全市场收盘 `sum(freeze_stock)` = **-120,500 / -128,200 / -113,700**；受影响账户 67/60/55 个；账户能通过 `sell()` 卖出 1500 股（实际只有 1000 股）。调用顺序确实应反过来 | `s03` P1；`s04`/`s05` |
| 4 | 全市场货币/股票守恒 | **货币：否证泄漏；股票：确认泄漏** | `sum(cash+freeze_cash)` 在 3 天 ×（开/盘中/收盘）共 9 个快照中**恒为 164,062,610,100.00**（无凭空产生/消失）；股票总量 299,994,700 → 299,992,000，**3 天净 -2,700 股**，来源是第 2 条；另外初始化就少 5,300 股。负数账户：cash/freeze_cash/tradable 均为 0，`freeze_stock` 为 55~67 个 | `s04`、`s05`、`s07` |
| 5 | 撮合是否真的发生、价格是否不动 | **确认市场机制失效** | 3 天分别 **23 / 24 / 26 笔**成交，成交量 37,300 / 48,300 / 58,100 股，成交价**全部是 7.22**；900 次 tick 中 `current_price` 变化 **0 次**，`high=low=open=7.22`；委托 311/326/328 笔，成交率约 7% | `s05` |
| 6 | 结算只处理 book、`intraday_kline.clear()`、每天换新 engine 的状态问题 | **部分确认（无重复结算；有状态丢失 + 盘后时间轴损坏）** | `settlement()` 只清理 `bids/asks`，`trades/orders/time_array` 仍留在旧对象；`build_market()` 每天 new engine，旧对象不可达。泄漏买单（第 1 条）永远不会被 settlement 退款。**没有发现重复结算**，但 UI 的盘后分时图固定为 `2026-01-11 09:30` 单点、按“今天”过滤后为 0 行；`destroy_market()` 从未被调用，账户/进度不保存 | `s06`、`s03` P2 |

---

## 1. 复现方式

所有脚本都在 `C:\private\Work\Cowboy\_audit`。PowerShell 下执行：

```powershell
cd C:\private\Work\Cowboy\src
$env:PYTHONIOENCODING='utf-8'
$py = 'C:\Users\bruce\IdeaProjects\VedioGen\modules\.venv\Scripts\python.exe'

& $py C:\private\Work\Cowboy\_audit\run_logged.py C:\private\Work\Cowboy\_audit\s01_matching_unit.py        C:\private\Work\Cowboy\_audit\out_s01.txt
& $py C:\private\Work\Cowboy\_audit\run_logged.py C:\private\Work\Cowboy\_audit\s02_account_double_deduct.py C:\private\Work\Cowboy\_audit\out_s02.txt
& $py C:\private\Work\Cowboy\_audit\run_logged.py C:\private\Work\Cowboy\_audit\s03_close_and_settlement.py  C:\private\Work\Cowboy\_audit\out_s03.txt
& $py C:\private\Work\Cowboy\_audit\run_logged.py C:\private\Work\Cowboy\_audit\s04_market_conservation.py   C:\private\Work\Cowboy\_audit\out_s04.txt
& $py C:\private\Work\Cowboy\_audit\run_logged.py C:\private\Work\Cowboy\_audit\s05_market_anatomy.py        C:\private\Work\Cowboy\_audit\out_s05.txt
& $py C:\private\Work\Cowboy\_audit\run_logged.py C:\private\Work\Cowboy\_audit\s06_time_and_state.py        C:\private\Work\Cowboy\_audit\out_s06.txt
& $py C:\private\Work\Cowboy\_audit\run_logged.py C:\private\Work\Cowboy\_audit\s07_ai_scale_units.py        C:\private\Work\Cowboy\_audit\out_s07.txt
```

脚本清单：

| 脚本 | 作用 |
|---|---|
| `s01_matching_unit.py` | 订单簿单元测试：多档穿透、FIFO、跨价、部分成交、撤单、top-5、真实玩家单 |
| `s02_account_double_deduct.py` | 被动卖单重复扣减、`get_portfolio_value` 漏算、部分成交/T+1 |
| `s03_close_and_settlement.py` | `close_market` 顺序、泄漏买单/卖单在结算中的不同命运、超卖窗口 |
| `s04_market_conservation.py` | 5 万 AI 账户、3 个模拟日、货币/股票总量与负数字段 |
| `s05_market_anatomy.py` | 3 个模拟日的成交笔数/价格/订单簿结构、双重扣减的宏观验证 |
| `s06_time_and_state.py` | 分时时间轴、`time_difference=None`、换引擎状态丢失、CSV 保存分支 |
| `s07_ai_scale_units.py` | AI 现金/订单规模、Pareto 分配、单位与 `trade_shares()` 公式 |

> 说明：`run_logged.py` 只是把脚本 stdout 同时镜像到 UTF-8 日志，便于引用中文输出；不改变被测代码。

---

## 2. 致命问题

### C1. 多档穿透时主动单剩余量计算错误：剩余部分既不成交也不挂单（确认）

**位置**
- `src\DealMaker.py:138`（BUY 分支）：
  `quantity -= sum(t['qty'] for t in trades[-len(trades):])`
- `src\DealMaker.py:154`（SELL 分支）同一行逻辑。
- 相关：`src\DealMaker.py:141-143` / `156-158`（只有 `quantity > 0` 才挂剩余）、`src\DealMaker.py:163-164`（订单对象数量按真实成交修正）。

**问题**
`trades[-len(trades):]` 在 `trades` 非空时就等于整个 `trades` 列表。于是第 2 档、第 3 档循环时，`quantity` 会**重复减去前几档的累计成交量**：

- 第 1 轮：`q ← Q - S1`
- 第 2 轮：`q ← (Q - S1) - S2`（S2 已包含 S1）
- 第 3 轮：`q ← ... - S3`（S3 又包含 S1、S2）

`S_k` 是累计成交量，所以 `q` 会很快变成负数；一旦 `q <= 0`，循环退出，真正的剩余量不会被 append 到 `bids/asks`。订单对象仍留在 `self.orders`，但已不在任何队列里，成为“泄漏订单”。

**最小复现 1（你给的场景，s01 A）**

3 档被动买单各 30 股：7.10 / 7.05 / 7.00；主动卖 100 股 @6.90。

正确订单簿结果：90 股全部成交（30+30+30），剩余 10 股挂在 6.90。
实际输出：

```
before: ['7.10', '7.05', '7.00'] bid qty: {'7.10': 30, '7.05': 30, '7.00': 30}
trades=3 traded_qty=70 detail=[('7.10', 30), ('7.05', 30), ('7.00', 10)]
[A] bids={'7.00': 20} asks={} current=7.00
[A] orders_in_dict=2 in_book=1 leaked=[('000004', '6.90', 30)]
```

解释：

- 实际只成交 **70** 股（不是 90）；
- 第 3 档 7.00 只被吃掉 10 股，还留 20 股被动买单；
- 主动卖单真实剩余 **30 股**（订单对象里仍是 30）既不成交、也不在 `asks`，即**订单丢失**；卖方这 30 股在 `freeze_stock` 里，收盘 `settle_accounts()` 会把它折回 `tradable`（s03 P3 证明不是永久丢失），但盘中不可用、盘口缺失；
- 正确结果应是 90 股成交 + `asks={6.90: 10}`。
- 镜像的买单泄漏（s01 B）更严重：`buy()` 为剩余量冻结的 `freeze_cash` 在收盘时没有任何路径退回（`settle_accounts()` 不碰现金，`settlement()` 只看 book），见 s03 P2 的 219 元、s01 J 的 230,680 元。

**最小复现 2（镜像，s01 B）**：3 档被动卖单 30 股（7.00/7.05/7.10，最优 7.00 先成交），主动买 100@7.30 → 实际成交 70（7.00 30 + 7.05 30 + 7.10 10），泄漏 30，剩 20 股在 7.10。

**最小复现 3（真实玩家单，s01 J）**

用 s05 实测出的第 1 天收盘卖盘：

`7.23×33,000 / 7.24×35,400 / 7.25×23,100 / 7.26×23,700 / 7.27×5,300`（共 120,500 股）

玩家买 1000 手（100,000 股）@7.30。正确应全部成交 100,000 股（卖盘足够），实际：

```
trades=2 traded_qty=68400 (correct=100000; 100000-68400=31600 is lost)
buyer: cash=274434.00 freeze_cash=230680.00 untradable=68400
leaked=[('000006', '7.30', 31600)]
asks left={'7.25': 23100, '7.26': 23700, '7.27': 5300}
after close: buyer freeze_cash=230680.00 ...
```

即：**31,600 股买不到，230,680.00 元冻结资金在 close 后仍然不退**（`settlement()` 只看 `self.bids`，泄漏单不在里面；`settle_accounts()` 也不处理 `freeze_cash`）。这是玩家可实际触发的重大资金锁死。

**最小复现 4（6 档扫单，s01 H）**：6 档各 10 股，主动卖 60@6.80 → 只成交 30（7.10+7.05+7.00），泄漏 30；说明 bug 不依赖“30 股”这个具体数量。

**为什么 2 档时看起来是对的（s01 C）**：2 档 30+30、卖 100 → 第 2 轮 `q=10 > 0`，订单被 append，随后 `order.quantity` 被修正为 40，恰好得到正确结果。**只要 buggy 的 `q` 在还有真实剩余时变成 <=0，就会丢单**；所以 2 档/首档全成交通常“看起来正常”，掩盖了问题。

**影响**
- 主动单剩余部分丢失，订单簿少了一个本应存在的挂单，后续撮合/盘口/结算全部偏离；
- 买单残余的 `freeze_cash` **永久锁死**（无法通过撤单、收盘、换日释放）；卖单残余的股票会在收盘被 `settle_accounts()` 折回，但盘中不可用，且卖单本身从盘口消失；
- 玩家“大单扫多档”是最常见操作，C1 是致命的撮合正确性缺陷。
- 全市场 AI-only 模拟中未触发：因为 AI 价格被 C4 钉死在当前价，主动单最多只穿 1 档（`s05` 中 `max price levels per aggressor = 1`，`leaked_n=0`）。**这不代表 bug 不存在，只代表当前 AI 行情让它没有暴露。**

---

### C2. 被动卖单成交时重复扣减 `tradable_stocks`，股票凭空消失（确认）

**位置**
- `src\DealMaker.py:196-198`（`aggressor.side == 'BUY'` 分支，成交的是挂着的卖单）：

```python
passive_user.tradable_stocks = passive_user.tradable_stocks - trade_qty
passive_user.freeze_stock = passive_user.freeze_stock - trade_qty
passive_user.cash = passive_user.cash + trade_qty * passive_price
```

- `src\TradingAccount.py:125-128`（`sell()` 在挂单时已经做过一次）：

```python
self.freeze_stock = self.freeze_stock + quantity - comp_stock
self.tradable_stocks = self.tradable_stocks - quantity
self.cash = self.cash + tmp_revenue
```

**问题**
卖单挂出时，`sell()` 已把 `quantity` 从 `tradable_stocks` 扣掉并放进 `freeze_stock`。之后这张卖单作为**被动单**被买单吃掉时，engine 又执行 `tradable_stocks -= trade_qty`，同一批股票被扣两次。`freeze_stock -= trade_qty` 和 `cash += ...` 本身是对的，唯独 `tradable_stocks` 多扣了一次。

**最小复现（s02 A）**

账户 A：1000 股、现金 1,000,000；先挂卖 500 股 @8.00；两个买家分别买 300、200 股。

```
A after placing resting sell   tradable=500 freeze_stock=500 => total_shares=1000
A after passive fill 300       tradable=200 freeze_stock=200 => total_shares=400
   expected tradable=500 freeze=200 (total 700)
A after passive fill 200       tradable=0   freeze_stock=0   => total_shares=0
   expected tradable=500 freeze=0 (A sold 500, still owns 500)
ACTUAL: tradable=0 freeze=0 -> 500 shares disappeared
A cash expected 1004000, actual 1004000.00
```

- 现金是对的（1,004,000 = 1,000,000 + 500×8）；
- **股票从 1000 变成 0，凭空消失 500 股**；
- 第一次 300 股成交就丢了 300 股（total 1000→400），第二次 200 股再丢 200 股。

**对照（s02 B）**：同样是卖 500 股，如果 A 是**主动卖**（直接吃掉别人的挂买），`sell()` 只扣一次，结果 `tradable=500, freeze=0`，正确。说明 bug 精确地只在“被动卖单成交”路径上。

**全市场宏观验证（s05）**

在 3 天 × 300 tick 的 `ShareMarket` 模拟中，统计所有成交里“主动方是 BUY”的成交量（这些成交必然打到挂着的卖单，触发 C2），与当天股票总量变化对比：

| 天 | 主动 BUY 成交量 | 主动 SELL 成交量 | 股票总量变化 | 预测 vs 实际 |
|---|---:|---:|---:|---|
| Day 0 | 0 | 37,300 | 0 | MATCH |
| Day 1 | 1,600 | 46,700 | -1,600 | MATCH |
| Day 2 | 1,100 | 57,000 | -1,100 | MATCH |

三天累计股票 **-2,700 股**，且与 C2 的预测**逐日精确相等**。这不是统计噪声，而是会计错误。

**影响**
- 每发生一次“被动卖单成交”，就销毁与成交量相等的股票；
- 卖方越挂单、越成交，持仓越少；长期运行会让股票总量单调下降（本模拟 3 天 -2,700；若行情活跃/玩家大单，按成交量线性放大）；
- `tradable_stocks` 还可能被扣成负数（随后 `sell()` 的持仓检查失效或错误拒绝）；
- 与 C3 的负 `freeze_stock` 叠加后，账户状态不可解释。

---

### C3. `close_market()` 结算顺序错误：tradable 多计、freeze_stock 为负、允许超卖（确认）

**位置**
- `src\Market.py:110-115`：

```python
def close_market(self):
    for s_account in self.accounts.values():
        s_account.settle_accounts()
    self.engine.settlement()
```

- `src\TradingAccount.py:39-42`：

```python
self.tradable_stocks = self.tradable_stocks + self.untradable_stocks + self.freeze_stock
self.untradable_stocks = 0
self.freeze_stock = 0
```

- `src\DealMaker.py:329-336`（settlement 对挂卖单）：

```python
_account.tradable_stocks = _account.tradable_stocks + _order.quantity
_account.freeze_stock = _account.freeze_stock - _order.quantity
```

**问题**
正确顺序应是：先 `engine.settlement()` 把挂单冻结的资金/股票退回，再 `settle_accounts()` 做 T+1 解锁。当前顺序反了：

1. `settle_accounts()` 先把 `freeze_stock`（500）加进 `tradable_stocks` 并清零；
2. `settlement()` 又对同一张挂卖单执行 `tradable += 500`、`freeze_stock -= 500`；
3. 结果 `tradable` 多 500，`freeze_stock = -500`。

**最小复现（s03 P1）**

A：1000 股；挂卖 500@8.00；B 挂买 500@7.90（冻结 3,950 元）。按项目顺序收盘：

```
A pre-close                         cash=1000000.00 tradable=500 freeze_stock=500 => total_shares=1000
B pre-close                         cash=996050.00 freeze_cash=3950.00
A after settle_accounts->settlement cash=1000000.00 tradable=1500 freeze_stock=-500 => total_shares=1000
B after settle_accounts->settlement cash=1000000.00 freeze_cash=0.00
```

正确结果应为 A `tradable=1000, freeze_stock=0`（卖单在收盘撤销，股票全部回到可交易）。实际 `tradable=1500`、`freeze_stock=-500`。

**顺序反过来（s03 对照）**：

```
A with settlement()->settle_accounts: cash=1000000.00 tradable=1000 freeze_stock=0
B with settlement()->settle_accounts: cash=1000000.00 freeze_cash=0.00
```

**超卖窗口（s03 P1 追加）**：

在错误的收盘状态上直接调用 `sell()`：

```
oversell check: A.sell(1500 shares) while true holding is 1000 -> returned True;
                tradable=0 freeze_stock=1000
```

`sell()` 的唯一校验是 `tradable_stocks < quantity`（`src\TradingAccount.py:113`），而 `tradable` 已被多计到 1500，所以它允许卖出 1500 股（实际只有 1000 股）。如果这笔卖单成交，会再叠加 C2 的双重扣减，造成额外股票损失。

**全市场实测（s04 / s05）**

- 收盘后 `sum(freeze_stock)`：Day 0 **-120,500**、Day 1 **-128,200**、Day 2 **-113,700**；
- `freeze_stock < 0` 的账户数：**67 / 60 / 55**；
- 同时 `tradable` 恰好多计同样的数量。例如 Day 0 收盘：
  - `tradable = 300,115,200`；
  - 真实总股票 = 299,994,700；
  - 多计 = 300,115,200 - 299,994,700 = **120,500**，正好等于当天收盘挂卖总量。
- 收盘后 `sum(tradable+untradable+freeze_stock)` 仍等于 299,994,700，**总量不因结算顺序改变**；坏的是 `tradable` / `freeze_stock` 的分布。下一天开盘时这些负的 `freeze_stock` 仍在（s04 next-open：`neg_freeze_stock=67`），要等到下一次 `settle_accounts()` 才被负数抵消，形成“每天开盘都可超卖昨日挂卖量”的窗口。

负数账户明细（s04 `account_stats`；`neg_*` 是计数）：

| 时点 | neg cash | neg freeze_cash | neg tradable | neg freeze_stock | sum(freeze_stock) |
|---|---:|---:|---:|---:|---:|
| Day 0 open | 0 | 0 | 0 | 0 | 0 |
| Day 0 close | 0 | 0 | 0 | 67 | -120,500 |
| Day 1 open | 0 | 0 | 0 | 67 | -120,500 |
| Day 1 close | 0 | 0 | 0 | 60 | -128,200 |
| Day 2 open | 0 | 0 | 0 | 60 | -128,200 |
| Day 2 close | 0 | 0 | 0 | 55 | -113,700 |

（`sum(freeze_stock)` 来自 s05 的收盘统计；`s04` 只打印 `neg_freeze_stock` 计数，两脚本同种子、同 tick 数，数值一致。）

**影响**
- 收盘/次日开盘的账户资产分布错误，`tradable` 虚高、`freeze_stock` 为负；
- 允许卖出超过真实持仓的股票（超卖）；
- 负 `freeze_stock` 会在下一次 `settle_accounts()` 中冲减 `tradable`，导致“今天可卖、明天突然少一截”的诡异体验；
- 修复方式明确：`close_market()` 内先 `self.engine.settlement()`，再对所有账户 `settle_accounts()`；T+1 解锁也应该在后。

---

### C4. AI 价格永远在“不可成交的一侧”，市场没有价格发现：900 tick 价格变化 0 次（确认）

**位置**
- `src\TradingAccount.py:176-197`（`trade_shares`）：

```python
if _operation == 'BUY':
    ...
    increase = ['0','0.01','0.02','0.03','0.04','0.05']
    weights = [0.25, 0.22, 0.19, 0.15, 0.12, 0.07]
    deal_price = trading_engine.current_price - Decimal(random.choices(...)[0])

elif _operation == 'SELL':
    ...
    deal_price = trading_engine.current_price + Decimal(random.choices(...)[0])
```

- `src\Market.py:165-168`：每 tick 随机抽 3 个 AI 账户，`calculate_confidence(1, ...)`。
- `src\TradingModel.py:31-34`：`market_data >= 0` 永远为真（调用方固定传 1），卖方向矩阵永远不会被使用。

**问题**
- AI 买单限价 = `current - δ`，**永远不高于当前价**；
- AI 卖单限价 = `current + δ`，**永远不低于当前价**；
- 只有 `δ=0`（概率 25%）的订单可能穿价；`δ>0` 的订单全部挂在当前价的不利一侧（买单挂在下面、卖单挂在上面），**AI 自己永远不会主动吃对手价**。

由此产生一个固定点：

- 买单能成交，只能打掉价格 ≤ `current-δ` 的卖单；这些卖单是之前以 `当时 current + δ'` 挂出的，只有 `当时 current ≤ 当前 current - δ` 时才会出现。初始空簿 + 当前价不变时不存在这种卖单；
- 卖单同理；
- 即使 `δ=0` 成交，成交价也等于 `current`，`current_price` 不变。

**实测（s05，3 天 × 300 tick，无玩家单）**

| 天 | 成交笔数 | 成交量（股） | 成交额（元） | 成交价集合 | 300 tick 内 current 变化 | high/low |
|---|---:|---:|---:|---|---:|---|
| Day 0 | 23 | 37,300 | 269,306 | {7.22} | 0 | 7.22/7.22 |
| Day 1 | 24 | 48,300 | 348,726 | {7.22} | 0 | 7.22/7.22 |
| Day 2 | 26 | 58,100 | 419,482 | {7.22} | 0 | 7.22/7.22 |

- 900 次 tick，**73 笔成交，全部在 7.22**；
- 每个主动单最多只穿 **1** 个价格档（`distinct price levels per aggressor: {1: 22}` 等）；
- 订单簿：收盘时 6 个买档、5 个卖档；Day 0 买盘挂单 **13,164,100 股**、卖盘仅 **120,500 股**；买一 7.22×3,297,400，卖一 7.23×33,000；
- 委托数 311/326/328，成交率约 7%（23/311 等）；
- 换手率公式值 0.000120 / 0.000155 / 0.000187，即 **0.012%–0.019%**；
- 全市场 `money` 不变、`shares` 只有 C2 带来的 -1,600/-1,100。

**结论**
- 不是“成交少一点”，而是**AI 单独完全无法推动价格**：价格是一个固定点，所有非零 δ 的委托都挂在不可成交侧；
- 玩家可以手动下一笔穿价单来“换锚”（例如玩家买 7.30，会把 current 抬到 7.27/7.30），之后 AI 才可能在新价位附近产生少量成交；但 AI 自身不会产生价格发现；
- 这直接导致“模拟股票交易”退化为静态盘口：日内分时图是一条 7.22 的水平线，K 线没有波动，AI 的财富/风险分层也几乎没有变化。
- 注意：`s05` 没有玩家单；有玩家单时价格可以被玩家推动，但 AI 仍然是“跟随/放大”而不是独立定价。这一点是静态推断（见第 6 节）。

---

## 3. 高严重度问题

### H1. AI 现金规模 15 倍、单笔下单 100 倍：AI 现金是 AI 流通市值的 113.6 倍（确认）

**位置**
- `src\Market.py:33-35`：现金阶梯 `volume = [1500,750,300,75,30,5]`，注释“1500 指 15,000,000，所以后面要乘以 10000”。
- `src\Market.py:150-156`：

```python
_level = random.choices(self.volume, self.percent, k=1)[0]
base_cash = Decimal(str(_level)) * 15
real_cash = base_cash + Decimal(f"{(np.random.normal(0,0.33) * self.change_dic[_level]):.2f}")
...
ua = TradingAccount(real_cash * 10000, integer_shares[i] * 100)
```

- `src\TradingAccount.py:184`（BUY）：

```python
invest = math.floor(self.cash * self.risk_preference / 500 / deal_price)  # 单位：手
self.buy(symbol, invest, deal_price, trading_engine)
```

- `src\TradingAccount.py:196`（SELL）：

```python
invest = int(self.tradable_stocks * self.risk_preference / 500)  # 单位：手
self.sell(symbol, invest, deal_price, trading_engine)
```

**问题 1：现金多乘了 15**
`base_cash = level * 15`，再 `* 10000`。以 level=1500 为例：

- 注释意图：1500 万 = 15,000,000；
- 实际：1500 × 15 = 22,500，×10000 = **225,000,000（2.25 亿）**，是意图的 **15 倍**。
- 全部阶梯都多 15 倍：750→112,500,000；300→45,000,000；75→11,250,000；30→4,500,000；5→750,000。

**问题 2：单笔下单比例多乘 100**
`invest` 被当作“手”，而 `buy()/sell()` 会再 `* 100` 变成股。按“cash*risk/500 元 → /price = 股”的直觉读法，应该只占 `risk/500`（risk=1 时 0.2%），实际：

```
invest(手) = cash * risk / 500 / price
cost = invest * 100 * price = cash * risk / 5
```

即 risk=1 时单笔买掉 **20% 现金**，risk=5 时 **100% 现金**；卖单同理是持仓的 20%–100%。这就是“多乘 100”。

**实测（s07）**

```
AI cash total=164,012,610,100.00 ; avg=3,280,317.81 ; top-3=[229,273,500, 229,161,700, 228,033,500]
AI shares=199,994,700 ; AI float market cap at 7.22=1,443,961,734.00
cash / AI float market cap = 113.6x
richest account cash=229,273,500, risk=5 -> 317,553 lots = 31,755,300 shares,
  cost=229,273,266.00 = 100.0% of cash, 15.88% of AI float
```

- AI 总现金 **1,640.1 亿元**，AI 流通市值（2 亿股 × 7.22）只有 **14.44 亿元**，**113.6 倍**；
- 单个最富账户 risk=5 的一笔买单可以下 **3,175.5 万股**，占 AI 流通盘的 **15.88%**；
- risk=1 的普通账户一笔也是 **90,800 股**（约 20% 现金）。

**影响**
- 买卖力量严重失衡：AI 现金可以买下整个流通盘 100 多次；只要玩家/机制允许成交，价格形成完全由资金洪流决定；
- 配合 C4（AI 不穿价），这些巨额买单只能堆在买盘（Day 0 收盘 1,316 万股买盘 vs 12 万股卖盘），形成“买盘无限厚、卖盘极薄”的假市场；
- 单笔 20%–100% 的仓位变动也不是“模拟散户”的合理量级。

### H2. `generate_account()` 账户数/股东数/初始股票分配的三处偏移（确认）

**位置**
- `src\Market.py:40`：`self.num_investors = 25000`
- `src\Market.py:63`：`self.generate_account(50000)`
- `src\Market.py:127-161`：

```python
samples = pareto.rvs(self.alpha, size=self.num_investors, scale=self.xm)
...
for i in range(1, amount):          # 从 1 开始 -> integer_shares[0] 永远不分配
    ...
    if i < self.num_investors:
        ua = TradingAccount(real_cash * 10000, integer_shares[i] * 100)
    else:
        ua = TradingAccount(real_cash * 10000, 0)
```

**问题**
1. `generate_account(50000)` 实际生成 **49,999** 个 AI 账户（`range(1, 50000)` → 1..49,999），加上 master 共 50,000 个 dict 项；
2. `pareto.rvs` 只生成 25,000 个持股样本，`i < 25000` 才持股 → 只有 **24,999** 个账户持股（i=1..24,999），另外 **25,000 个账户持股为 0**；
3. `range(1, amount)` 跳过 `integer_shares[0]`，**第一个 Pareto 样本（`integer_shares[0]=53` 手，即 5,300 股）没有分配给任何账户**。

**实测（s07）**
```
accounts in dict=50000  AI list=49999  num_investors=25000
accounts with initial shares>0: 24999; accounts with 0 shares: 25000
AI shares=199994700 (target total_shares*100 = 200000000); missing=5300
```
- 初始化总股票 = 299,994,700，而不是设计的 300,000,000；**少 5,300 股**（`integer_shares[0]=53`，×100=5,300）；
- 一半 AI 账户没有股票，只有现金，且现金很大 → 天然只能买、不能卖，进一步加剧 C4/买盘堆积。

**影响**
- “5 万投资者”名不副实：实际 49,999 个 AI 账户、24,999 个股东；
- 初始股票总量与 `total_shares` 设计值不一致（-5,300）；
- 25,000 个零持股账户只能产生买盘，市场结构失真。

### H3. `get_portfolio_value()` 漏算 `freeze_stock`（确认）

**位置**：`src\TradingAccount.py:145-152`

```python
stock_value = current_price * (self.tradable_stocks + self.untradable_stocks)
return stock_value + self.cash + self.freeze_cash
```

**问题**
挂卖单时 `sell()` 把股票从 `tradable` 移到 `freeze_stock`；`get_portfolio_value()` 只算 `tradable + untradable`，**完全忽略 `freeze_stock`**。于是账户一挂卖单，总资产立刻“缩水”。

**实测（s02 C）**
```
after resting sell 500 @8.00: tradable=500 freeze_stock=500 cash=1000000.0
get_portfolio_value(7.22)=1003610.00
true value (incl. freeze_stock)=1007220.00
understatement=3610.00
```

**影响**
- AI 财富分层（`TradingModel.calculate_confidence` 用总资产判断 1500/750/300/75 档）会在挂单后错误降档；
- 玩家 UI 的“总资产”在挂卖单期间少算 `freeze_stock × price`；
- C3 造成 `freeze_stock` 为负时，这个漏算反而变成**高估**（负负得正），两种错误叠加后 UI 数字不可信。

### H4. `time_span` 配置矛盾：一天只有 2 分钟；改成 60 分钟会直接崩溃（确认）

**位置**
- `src\DealMaker.py:67`：`self.time_span = 2  #每天的交易时长（分钟）`
- `src\MainUI.py:58`：`self.time_span = 60`
- `src\MainUI.py:318`：`self.time_span = self.market.engine.time_span` ← 把 60 覆盖成 2
- `src\MainUI.py:487`：`if time_diff >= timedelta(minutes=self.time_span):` 结束当天
- `src\DealMaker.py:87-93`（`_init_intraday_time_array`）：

```python
for i in range(1, self.time_span):
    temp_time = datetime(today.year, today.month, today.day, 9, 30+i-1)
```

- `src\DealMaker.py:254-287`（`get_intra_day_price`）用 `time_array` 与 `price_dict.values()` 构造 DataFrame。

**问题**
1. UI 想要 60 分钟一天，但第 318 行把 `self.time_span` 改成 engine 的 2，于是每个“交易日”只有 **2 分钟**；
2. `_init_intraday_time_array` 的 `30+i-1` 不处理小时进位：`time_span=60` 时 `i=31` → `minute=60` → `ValueError: minute must be in 0..59`；
3. 即使修掉进位，`_init_intraday_time_array` 会预填 `time_span-1` 个未来分钟，而 `price_dict` 只有第一次调用产生 1 个价格；第 262 行 `if now_minute in self.time_array` 会命中预填项，导致 `DataFrame({'day': time_array(长度 n), 'close': price_dict.values()(长度 1)})` → `ValueError: All arrays must be of the same length`。

**实测（s06 F）**
```
time_span=3:  ValueError: All arrays must be of the same length
time_span=30: ValueError: All arrays must be of the same length
time_span=60: ValueError: minute must be in 0..59
```

**影响**
- 当前只有 `time_span=2` 能跑：一天 2 分钟，30 天游戏约 1 小时，而不是 30 小时；
- 谁把 `time_span` 改回 UI 意图的 60，`initialize_data()` 或第一次 `get_intra_day_price()` 就会崩；
- 配合 H6，2 分钟一天使得分时图的数据点极其稀疏。

### H5. 每天 new engine + `destroy_market` 从未调用：交易/订单/进度全部丢失（确认）

**位置**
- `src\Market.py:103-105`：`build_market()` 直接 `self.engine = StockMatchingEngine(open_price=_open_price)`，旧 engine 丢弃；
- `src\Market.py:171-188`：`destroy_market()` 才会写 `accounts.pkl/config.pkl`；
- `src\MainUI.py:543-568`：`closeEvent()` 只 `save_to_pickle(self.recent_kline)`，**没有调用 `market.destroy_market()`**；
- `src\MainUI.py:299`：每次启动无条件 `self.market.date_index = 0`；
- `src\MainUI.py:302-309`：`load_trans_data()` 在 `date_index<0` 时返回 `original_data.pkl`；`running_data.pkl` 只在返回 None 时读（永远不会发生），且读到的 `kline_df` 没有赋给 `self.recent_kline`。

**问题**
1. 每个交易日结束 `build_market()` 换新 engine：旧 engine 的 `trades`、`orders`、`time_array`、`price_dict`、`vol/high/low` 全部不可达；
2. `destroy_market()` 从未被调用 → `accounts.pkl`/`config.pkl` 不写，账户、日期进度、玩家持仓都不保存；
3. `date_index` 每次启动被重置为 0 → 即使有存档也不会续档；
4. `running_data.pkl` 虽然保存了，但启动路径永远读 `original_data.pkl`，实际是死代码；
5. `s06 C` 实测：`settlement()` 后旧 engine `trades=1, orders=2` 仍在，但 `build_market()` 后 `market.engine` 是全新对象（`new trades=0, new orders=0, new_time_difference=None`），旧对象不可达。

**实测（s06 C/D）**
```
before settlement: trades=1 orders=2 ...
after settlement : trades=1 orders=2 ... intraday_kline={} close_price=7.30
after build_market: new engine is old? False; new trades=0 new orders=0 new_time_difference=None
old engine still holds trades=1 orders=2 but is unreachable from the market
...
new engine trades[0] raises IndexError: list index out of range
non-empty case: keys is dict_keys([...]); `if not keys:` is False -> writer never runs
```

**影响**
- 玩家每天的交易、AI 成交历史、当日分时数据在换 engine 时丢失；
- 退出程序后账户/进度不保存，下次启动从第 1 天重新生成 5 万账户；
- `data.csv` 的保存分支还是反的（`if not keys:`），即使有成交也不会写；
- 这是一个“模拟经营”游戏最致命的持久化缺陷之一。

### H6. 盘后/换引擎后的分时时间轴固定为 `2026-01-11 09:30`，图表为空（确认）

**位置**
- `src\DealMaker.py:254-259`：

```python
if self.time_difference is None:
    now_minute = datetime.strptime('2026-01-11 09:30:00', "%Y-%m-%d %H:%M:%S")
else:
    now_minute = pd.Timestamp.now()+self.time_difference
    now_minute = now_minute.floor('min')
```

- `src\Market.py:104`：新 engine 的 `time_difference` 初始为 `None`；
- `src\MainUI.py:391-397`：`intraday_df[intraday_df.index.date == today.date()]`，`today` 是真实今天（2026-12-14）。
- `src\MainUI.py:318/494`：每天 rollover 后只 `build_market()`，没有再次 `initialize_data()`。

**问题**
`ShareMarket.build_market()` 新建的 engine 没有 `time_difference`；只有 `MainUI.on_start_market()`（第一次按开始）才调用 `engine.initialize_data()`。因此：

- 第 1 天：`initialize_data()` 把虚拟时间对齐到 9:30，分时图正常起步；
- 第 2 天起：新 engine `time_difference=None`，`get_intra_day_price()` 永远返回 `2026-01-11 09:30:00` 这一个点，`price_dict` 每次覆盖同一个 key；
- `MainUI` 又按“真实今天”过滤 → 0 行，分时图空白。

**实测（s06 A）**
```
fresh engine time_difference=None time_span=2
call 1 (7.25): rows=1 time_array=['2026-01-11 09:30:00']
call 2 (7.30): rows=1 time_array=['2026-01-11 09:30:00']
call 3 (7.35): rows=1 time_array=['2026-01-11 09:30:00']
MainUI filter today=2026-12-14: rows kept=0 (chart would be empty)
```

**影响**
- 第 2 天起日内分时图空白/单点；
- 日 K 线仍然由 `_update_kline()` 根据 `date_array` 拼出来，但日内成交量、分时价格序列全部失真；
- 与 H4 叠加：一天只有 2 分钟，分时图本来也只有 1~2 个点。

### H7. `cancel_order()` 不退回冻结资金/股票（latent，但一旦接入 UI 就是资金锁死）

**位置**：`src\DealMaker.py:213-235`

```python
def cancel_order(self, order_id: str) -> bool:
    ...
    for price_level in self.bids.values():
        for i, o in enumerate(price_level):
            if o.order_id == order_id:
                del price_level[i]
                break
    ...
    del self.orders[order_id]
    self._update_price_heaps()
    return True
```

**问题**
- engine 只操作 `bids/asks/orders`，不碰 `TradingAccount`；
- 买单撤销后 `freeze_cash` 不退，卖单撤销后 `freeze_stock` 不退、`tradable_stocks` 不返还；
- 当前 UI 没有调用 `cancel_order`（grep 只在 `DealMaker.py:364` 的 `__main__` 示例出现），所以暂时是潜在缺陷；一旦加“撤单”按钮，直接资金/股票锁死。

**实测（s01 I / I2）**
```
after sell (resting): cash=1000000.0 fcash=0.0 trad=500 untrad=0 fstock=500 shares=1000
cancel_order(000001) -> True
after cancel:         cash=1000000.0 fcash=0.0 trad=500 untrad=0 fstock=500 shares=1000 book={}
=> 500 shares still frozen
```

边界行为（s01 I2）：同价两单，撤第一单后第二单仍在；撤第二单后 `asks` key 与 `ask_prices` 都清空；撤不存在订单返回 False。**移除逻辑正确，缺的是账户退款。**

### H8. AI 风险 4/5 永远不会出现；`market_data` 固定为 1，看跌分支是死代码（确认）

**位置**
- `src\TradingAccount.py:44-53`：

```python
if total_value > 1000000:   weights [0.8,0.2,0,0,0]
elif total_value > 500000:  weights [0.6,0.3,0.1,0,0]
else:                       weights [0.01,0.05,0.12,0.35,0.47]
```

- `src\Market.py:150-152`：最穷账户 base cash = 5×15×10000 = 750,000；加噪声后实测最小总资产 **699,800**；
- `src\Market.py:168`：`calculate_confidence(1, ...)` 永远传 1；
- `src\TradingModel.py:31-34`：`if market_data >= 0: buy_opt else: sell_opt`。

**问题**
- 每个账户总资产都 > 500,000，因此 `cal_risk_prefer` **永远走 >500k 分支**，risk 只能是 1/2/3；`weights` 分支（risk 4/5、47% 概率 risk=5）是不可达死代码；
- 实测 risk 分布：`{1: 32338, 2: 13699, 3: 3962, 4: 0, 5: 0}`；
- `market_data` 永远为 1，`sell_opt` 永远不会被选中；AI 永远按偏多矩阵交易，没有熊市/趋势切换。

**影响**
- 设计中的“激进型 AI”不存在，最大仓位只有 risk=3 的 60% 现金/持仓；
- 但即使这样，H1 的 100 倍下单仍让单笔仓位达到 60%；
- 市场没有下跌趋势来源，进一步支持 C4 的“价格不动”。

---

## 4. 中严重度问题

### M1. `trade_shares()` BUY 分支的涨跌幅判断有运算符优先级错误（确认）

**位置**：`src\TradingAccount.py:177`

```python
if (trading_engine.current_price - trading_engine.close_price/trading_engine.close_price) < -0.07:
```

**问题**
表达式实际是 `current - (close/close)` = `current - 1`，而不是 `(current-close)/close`。对于 7 元股票，`current-1 ≈ 6.2`，永远不 `< -0.07`，所以“跌超 7% 时按跌停价买入”的分支**永远不执行**。

**实测（s07 E）**
```
current=6.64, close=7.22
`(current - close/close) < -0.07` = 5.64 < -0.07 = False
intended `(current-close)/close < -0.07` = True
```

**影响**
- 原本想在暴跌时提供流动性的逻辑失效；
- 实际 BUY 永远走 `current - δ`，与 C4 的固定点一致。

### M2. `bid_prices/ask_prices` 只保留 5 档：不阻断撮合，但与 C1 组合后会导致“扫不到第 4 档以后”（部分确认）

**位置**
- `src\DealMaker.py:102-104`：`sorted(self.bids.keys(), reverse=True)[:5]`、`sorted(self.asks.keys())[:5]`
- `src\DealMaker.py:130/146`：撮合循环只检查 `ask_prices[0]` / `bid_prices[0]`
- `src\DealMaker.py:136/152`：`heapq.heappop` 作用在已排序列表上

**验证**
- 第 6 档不会永久不可成交：当更优的 5 档被删除后，`_update_price_heaps()` 会重新排序，把第 6 档纳入（s01 H2：撤掉前 5 档后 `bid_prices=['6.85']`，主动卖 10@6.85 正常成交）；
- 但 6 档各 10 股、主动卖 60 股时，实际只成交 30 股（s01 H），原因是 C1 在第 3 档把剩余量算成 0，而不是 top-5 截断本身；
- `heapq.heappop` 对已排序列表并非正确的堆操作，但当前“删 key → heappop → 重新排序”三步恰好能跑；这是**语义错误但暂时被掩盖**。

**影响**
- top-5 截断本身不破坏价格优先（更差的档位本来就应该后成交），但在 C1 未修的情况下会放大“扫单丢失”；
- 若以后把 `_update_price_heaps` 的即时重排去掉，`heappop` 会返回错误档位（对 bid 列表尤其危险）。

### M3. `get_orderbook()` 的 `best_bid/best_ask/spread` 使用字典迭代顺序，不是价格顺序（确认）

**位置**：`src\DealMaker.py:106-112` + `:237-249`

```python
prices = sorted(self.bids.keys(), reverse=True)[:depth]
return [(p, sum(o.quantity for o in orders)) for p, orders in self.bids.items() if p in prices]
```

返回列表按 `self.bids` 的**插入顺序**，不是价格顺序；`get_orderbook()` 直接取 `top_bids[0][0]` 当 `best_bid`。

**实测（s01 G）**
```
bid_prices(sorted)=['7.10', '7.00']
_get_top_bids=[('7.00', 10), ('7.10', 10)]
get_orderbook best_bid=7.00 best_ask=0 top_bids=[('7.00', 10), ('7.10', 10)]
```
（正确 best_bid 应为 7.10）

**影响**
- `get_orderbook()` 的 best/spread 不可信；
- `MainUI` 当前用的是 `get_snapshot()`（它按 `bid_prices/ask_prices` 顺序遍历，没这个问题），所以这是 API/未来功能缺陷，不是当前 UI 的直接 bug。

### M4. 单位与显示不一致：换手率/涨跌幅/振幅/成交量（确认）

**位置**
- `src\DealMaker.py:283`：`'换手率': self.vol/3.11/10000/10000` = `vol/3.11e8`，隐含流通股本 **3.11 亿股**；
- 实际 AI 流通股 199,994,700（约 2.0 亿股）→ 隐含股本/实际 = **1.56 倍**，换手率被低估约 36%；
- `src\MainUI.py:470-472`：涨跌幅、换手率都用 `f"{value:.2f}"`，但存的是**小数**（0.05 表示 5%），显示成 “0.05” 而不是 “5.00%”；
- `src\DealMaker.py:280`：`'振幅': Decimal('0.0')` 写死；
- 成交量：engine 的 `self.vol` 是**股**，UI 直接 `str()` 显示；`original_data.pkl` 的 `Volume` 是**手**（254,709 手 ≈ 2,547 万股），单位不一致。

**实测（s07 D）**
```
vol=37300 -> turnover=0.000119935... (implied float 311,000,000; actual 199,994,700)
MainUI :.2f -> '0.00'
price change 7.22->7.29: fraction 0.009695... -> :.2f -> '0.01' (should be 0.97%)
振幅 hard-coded 0.0
```

**影响**
- 玩家看到的涨跌幅/换手率/振幅基本没有意义；
- 与历史 K 线（百分数 8.18、成交量 254,709 手）混在同一张表里，单位不可比。

### M5. `date_array` 只有 30 天，`days_limit=60`；第 31 天会 `IndexError`（静态推断 + 代码行）

**位置**
- `src\Market.py:62`：`generate_dates(30, '2026-01-10')`
- `src\MainUI.py:49`：`self.days_limit = 60`
- `src\MainUI.py:341`：`midnight = datetime.strptime(self.market.date_array[self.market.date_index], ...)`
- `src\MainUI.py:491`：每天 `date_index += 1`

**问题**
`date_array` 只有索引 0..29；第 30 天收盘后 `date_index` 变成 30，下一次 `_update_kline()` 访问 `date_array[30]` → `IndexError`。`days_limit=60` 没有被任何结束逻辑使用。

**影响**
- 游戏无法按设计跑 60 天；30 天后 UI 报错；
- `generate_dates` 生成的是自然日（含周末），不是交易日。

### M6. `settlement()` 只结算 book；`orders/trades` 不清；泄漏单永远不结算（确认部分）

**位置**：`src\DealMaker.py:319-338`

```python
for key in self.bids: ...   # 只遍历当前 book
for key in self.asks: ...
self.bids.clear()
self.asks.clear()
self.intraday_kline.clear()
self.close_price = self.current_price
```

**问题**
- 只处理“还在 book 里”的订单；C1 产生的泄漏订单（在 `self.orders` 但不在 `bids/asks`）永远不会被 settlement 退款；
- `self.orders`、`self.trades`、`time_array`、`price_dict` 都没有清；
- 由于 H5 每天换新 engine，这些残留对象不可达，所以“没有重复结算”；但如果 `next_day_market()`（当前按钮未连接）在同一个 engine 上复用，就会带着旧 `orders/trades/time_array` 进入下一天。

**实测（s03 P2/P3）**
```
P2 leaked buy: freeze_cash=219.00 after close #1 and #2 (永不退款)
P3 leaked sell: settle_accounts 把 freeze_stock=30 折回 tradable，股票被“意外”释放
```
买/卖不对称：泄漏的买单资金永久锁死；泄漏的卖单股票被 `settle_accounts` 顺手捞回。

**影响**
- 与 C1 叠加造成资金锁死；
- 若未来复用 engine，会重复处理旧 `orders`。

### M7. `initialize_data()` 不清订单簿/成交记录（确认）

**位置**：`src\DealMaker.py:71-83`

```python
def initialize_data(self):
    ...
    self.time_difference = ...
    self._init_intraday_time_array()
    self.current_price = self.open_price
    ...
    self.vol = 0
    self.price_vol = Decimal('0.0')
```

**问题**
只重置价格/时间/成交量，**不清 `bids/asks/orders/trades`**。`MainUI.on_start_market()` 在 `refresh_data()` 已经跑过一次 `run_market()` 之后才调用 `initialize_data()`，所以启动前那几笔 AI 挂单/成交会带进“新的一天”。

**实测（s06 E）**
```
before initialize_data: asks=1 orders=1 current=7.22
after  initialize_data: asks=1 orders=1 current=7.22
```

**影响**
- “开始交易”不是干净的开盘；
- 与 H5 换引擎叠加时影响有限，但在同 engine 复用/重启场景下会污染状态。

### M8. 手动交易入口的边界：空输入异常、只能在计时器运行时交易（确认）

**位置**：`src\MainUI.py:499-523`

```python
def on_buy(self):
    if self.start_btn.isEnabled():
        return
    price = Decimal(self.price_edit.text()).quantize(...)   # 空字符串 -> InvalidOperation
    amount = self.amount_edit.text()
    if price and amount: ...
```

**问题**
- `Decimal('')` 在 `if` 判断之前就抛 `decimal.InvalidOperation`，不会进入 `QMessageBox` 提示；
- `if self.start_btn.isEnabled(): return`：开始按钮启用时（未开始/已收盘）直接返回；只有计时器运行、按钮禁用时才能下单。这不是“盘中可交易”的直观语义，且收盘后到下次开始前玩家无法下单；
- `on_buy()` 内部又调 `refresh_data()`，会额外跑一次 `run_market()` 并可能立刻触发收盘。

**影响**
- 空输入会让 Qt 槽函数抛异常（控制台 traceback，GUI 可能无提示）；
- 交易时机受限，且手动交易会推进 AI 行情。

### M9. 账户方法的零数量/错误信息问题（确认，静态）

**位置**：`src\TradingAccount.py:56-100`、`:102-143`

- `buy(symbol, 0, ...)`：`add_limit_order` 对 `quantity <= 0` 返回 `[]`，但 `buy()` 仍返回 `True`、写一条 0 股 history；`sell()` 同理，还会打印“卖出成功：0 股”。
- `sell()` 失败信息（`:114`）打印 `self.stocks`（初始化后不再更新），而不是 `tradable_stocks`，会误导。
- `self.stocks` 字段在 `buy/sell` 后从未更新；只有 `tradable/untradable/freeze_stock` 在变。
- `initial_capital`（`:31`）只在初始化时算一次，之后不更新。

**影响**
- AI 可能产生 0 股“成交”记录（s05 中 `卖出成功` 计数 166~175，但实际订单 311 笔，包含 0 股/未成交）；
- 错误提示的数字不可信；`stocks` 字段是死字段。

### M10. `_initialize_data()` 的 `running_data.pkl` 分支没赋值（静态）

**位置**：`src\MainUI.py:302-309`

```python
self.recent_kline = self.market.load_trans_data()
if self.recent_kline is None:
    kline_df = pd.read_pickle('running_data.pkl')   # 没有 self.recent_kline = kline_df
else:
    self.recent_kline = self.recent_kline.rename(...)
```

**问题**
如果 `load_trans_data()` 返回 None（`date_index>=0`），局部变量 `kline_df` 没有被赋回 `self.recent_kline`，下一行 `self.recent_kline.select_dtypes(...)` 会对 None 调用 → `AttributeError`。当前启动路径 `date_index=-1` 不会走到这里，所以是死代码；但它说明“续档读取 running_data”的路径没写完。

### M11. `_load_saved_data()` 的 `master_id` 未绑定（静态）

**位置**：`src\Market.py:66-84`

```python
if Path("config.pkl").exists():
    ...
    master_id = self.config_dic['master_id']
else:
    print("config.pkl文件不存在。")

if Path("accounts.pkl").exists():
    self.accounts = pd.read_pickle('accounts.pkl')
    self.master_account = self.accounts[master_id]   # 若 config.pkl 不存在 -> UnboundLocalError
```

**问题**
若只有 `accounts.pkl` 没有 `config.pkl`，`master_id` 未定义；若只有 `config.pkl`，`master_account` 保持 None，后续 `run_market`/UI 会崩。由于 `destroy_market()` 从未调用、且 `date_index` 启动被重置，这条路径目前不可达，但属于潜在启动崩溃。

### M12. `_update_kline()` 的股票代码 typo 与异常兜底（静态）

**位置**：`src\MainUI.py:345-357`

```python
'股票代码': '600788',
```

**问题**
项目股票是 **600778**，这里写成 600788；K 线历史里会混入错误代码。

- `refresh_data()` 用 `QMessageBox.critical(self, "错误", ...)` 包住整个刷新；任何数据问题都会弹模态框，且 800ms 定时器可能连续弹。
- `统计` 面板“昨收”显示的是 `intraday_kline['Open']`（今日开盘），不是上一日收盘；在本模型 open=prev close 时恰好相等，但语义错误（`src\MainUI.py:466`）。

---

## 5. 低严重度 / 代码质量

| 编号 | 位置 | 问题 | 说明 |
|---|---|---|---|
| L1 | `src\DealMaker.py:136,152` | `heapq.heappop` 作用在 `sorted()` 列表上 | 当前因紧接着 `_update_price_heaps()` 而恰好正确；不是合法堆用法，删掉重排就会出错 |
| L2 | `src\DealMaker.py:122-125,163-164` | 完全成交的主动单永远留在 `self.orders`（quantity=0） | s01 F：`orders keys=['000002'] quantities=[0]`；内存/`cancel_order` 语义污染，长期累积 |
| L3 | `src\DealMaker.py:106-112` | `_get_top_bids/_get_top_asks` 返回插入顺序 | 见 M3；`get_snapshot` 未受影响 |
| L4 | `src\DealMaker.py:213-235` | `cancel_order` 的外层循环不 `break`；`if not self.bids[order.price]` 会通过 defaultdict 创建空 key 再删除 | 功能上能跑，但边界不干净；配合 H7 缺退款 |
| L5 | `src\DealMaker.py:22-26` | `Order.__lt__` 定义了但 deque 路径没用 | 仅当未来改用 `heapq` 操作 Order 时才会用到，且与当前 side 逻辑耦合 |
| L6 | `src\DealMaker.py:342` | `StockMatchingEngine('AAPL')` | `open_price` 收到字符串，仅 `__main__` 测试；正常运行不经过 |
| L7 | `src\DealMaker.py:269-272` | high/low 只在 `get_intra_day_price()` 调用时更新 | 两次 UI 刷新之间的极值会丢失；若 UI 不刷新，日内高低点永远不变 |
| L8 | `src\DealMaker.py:262` | `if now_minute in self.time_array` 对 list 做 O(n) 查找 | 天长度 2 时无所谓；改成 60 分钟会退化 |
| L9 | `src\MainUI.py:470-472` | 涨跌幅/换手率 `:.2f` 格式化为百分数 | 见 M4 |
| L10 | `src\MainUI.py:49` | `days_limit=60` 未使用 | 与 30 天 `date_array` 矛盾，见 M5 |
| L11 | `src\MainUI.py:553-558` | `if not keys:` 写反；`trades[0]` 空列表 IndexError | 见 H5/s06 D，`data.csv` 实际永不写 |
| L12 | `src\MainUI.py:466` | “昨收”=今日 Open | 语义问题，模型下数值碰巧相等 |
| L13 | `src\MainUI.py:345-357` | `'600788'` typo | 见 M12 |
| L14 | `src\DealMaker.py:119-120` | `quantity<=0` 直接 return [] | 账户层 `buy/sell` 仍返回 True，见 M9 |
| L15 | `src\Market.py:86-91` | `load_trans_data` 只在 `date_index<0` 读 original | 与 H5 的续档路径冲突 |

---

## 6. 额外排查结论（对应你要求“自行排查”的条目）

### 6.1 价格-时间优先
- **同价 FIFO：正确。** `bids/asks` 是 `Dict[Decimal, deque]`，`append/popleft`，s01 D 实测 7.10 同价 A=40、B=40，主动买 60 → 先 A 40 后 B 20，剩余 B 20。
- **跨价：正确。** 成交价取被动价（ask 或 bid），s01 E 实测：挂卖 7.05，主动买 7.10 → 成交 7.05×20；镜像挂买 7.10、主动卖 7.05 → 成交 7.10×20。
- **部分成交：正确。** 被动单数量递减、未成交部分留在队首；s01 D/H、s02 A 均可见。
- **撤单：移除逻辑正确，账户退款缺失。** s01 I2：同价两单撤一单后另一单保留；撤最后一单清空 key/价格列表；撤不存在订单返回 False。s01 I：撤单后 500 股仍冻结，见 H7。
- **top-5：** 不阻断成交（s01 H2），但 C1 会在第 3 档左右把剩余量算成 0，导致“看起来 top-5 之外扫不到”。`heapq` 是代码坏味道，不是当前错误来源。

### 6.2 `StockMatchingEngine` 的 5 档与 `heapq`
- `_update_price_heaps()` 每次从 `self.bids/asks` 全量 key 重新排序取 5，因此“第 6 档”在更优档位消耗后能重新进入（s01 H2：撤掉前 5 档后 `bid_prices=['6.85']`，卖 10@6.85 成交）。
- `heapq.heappop` 对已排序列表不是正确堆操作，但它在当前调用序列中恰好弹出索引 0（最优价），随后 `_update_price_heaps()` 又把列表恢复为排序列表，所以**当前能跑，语义错误**（L1/M2）。

### 6.3 `TradingAccount.buy/sell` 账务
- **主动买**：`buy()` 在 `add_limit_order` 之后按 `comp_stock` 更新 `untradable/freeze_cash/cash`；s02 D 实测部分成交 500/800：`cash=993600, freeze_cash=2400, untradable=500`，后续被动成交 300：`freeze_cash=0, untradable=800`，`settle_accounts()` 后 `tradable=800`，**自洽**。
- **主动卖**：`sell()` 在 engine 之后 `tradable -= quantity`、`freeze_stock += quantity-comp`；s02 B 实测 500 股卖出后 `tradable=500, freeze=0`，**正确**。
- **被动卖**：C2 重复扣减，**错误**。
- **被动买**：engine 在 `aggressor.side == 'SELL'` 时 `freeze_cash -= qty*price`、`untradable += qty`；对“已冻结的挂买”是自洽的（s02 D），因为冻结是在挂单时按 limit price 做的，而被动买按自己的 limit price 成交。
- **T+1**：`untradable_stocks` 表示当日买入；`settle_accounts()` 在收盘把它并入 `tradable`；与 C3 的顺序 bug 独立时是自洽的（s02 D）。但 C3 让 `settle_accounts()` 先跑，T+1 解锁与挂卖返还混在一起，导致 `freeze_stock` 为负。
- **`get_portfolio_value`**：漏 `freeze_stock`（H3）。
- **撤单**：无退款（H7）。
- **0 数量**：`buy/sell(0)` 返回 True 并写 history（M9）。

### 6.4 `TradingModel` / `ShareMarket` 的 AI 参数
- `num_investors=25000` vs `generate_account(50000)`、`range(1, amount)` 跳过索引 0、25,000 个零持股账户（H2）。
- 现金 `level*15*10000`，1500 档实际 2.25 亿 vs 注释 1500 万（15 倍，H1）。
- 单笔 `cash*risk/500/price` 手 ×100 = `cash*risk/5`，即 20%–100% 现金，而非 0.2%–1%（100 倍，H1）。
- 买卖限价方向见 C4；`change_limit=(close/10)` 本身是 10%，正确。
- 风险 4/5 不可达；`market_data` 固定 1（H8）。
- 换手率隐含 3.11 亿流通股 vs 实际 2.0 亿（M4）。

### 6.5 `get_intra_day_price` 时间轴
- `initialize_data()` 后：同一分钟重复调用只保留一个点（价格覆盖），正常；跳过的分钟不补点（s06 B：09:30、09:31、09:33，09:32 缺失）。
- 新 engine 没有 `initialize_data()`：`time_difference=None` → 恒为 `2026-01-11 09:30:00` 单点（s06 A/H6）。
- `time_span=3/30`：`time_array` 预填长度 ≠ `price_dict` 长度 → `ValueError`；`time_span=60`：分钟数 60 直接 `ValueError`（s06 F/H4）。
- 跨日：engine 每天换新，分时数据不跨日保留；`date_array` 是模拟日期，分时 x 轴却用真实“今天”过滤（H6）。

---

## 7. 已用脚本验证 vs 仅静态推断

### 已用脚本验证（有可复现输出）
- C1：s01 A/B/C/H/J（70 vs 90、68,400 vs 100,000、230,680 冻结）。
- C2：s02 A（500 股消失）；s05（每日 -1,600/-1,100 与 BUY 成交精确匹配）。
- C3：s03 P1（tradable 1500/freeze -500、超卖 1500）；s04/s05（聚合 -120,500/-128,200/-113,700，67/60/55 个负账户）。
- C4：s05（73 笔全 7.22，900 tick 0 次价格变化，23/24/26 笔）。
- H1：s07（AI cash 164,012,610,100，113.6×，risk=1 20%、risk=5 100%、单笔 15.88% 流通盘）。
- H2：s07（49,999 AI、24,999 持股、25,000 零持股、少 5,300 股）。
- H3：s02 C（少算 3,610）。
- H4：s06 F（time_span=3/30/60 的 ValueError）。
- H6：s06 A（假时间戳 2026-01-11 09:30，MainUI 过滤 0 行）。
- H7：s01 I/I2（撤单后 500 股仍冻结；边界移除正确）。
- H8：s07 C（risk 4/5=0，min 总资产 699,800）。
- M1：s07 E（5.64 < -0.07 = False）。
- M2：s01 H/H2（6 档扫单只成交 30；撤掉前 5 档后第 6 档可成交）。
- M3：s01 G（best_bid=7.00 vs 正确 7.10）。
- M4：s07 D（换手率/涨跌幅格式化）。
- M5：s04/s05 的 `date_array` 与 `time_span` 输出 + 代码行静态推断第 31 天越界。
- M6：s03 P2/P3（泄漏买单 219 永不退；泄漏卖单被 settle 释放）；s06 C（settlement 后 trades/orders 仍在）。
- M7：s06 E（initialize_data 后 book/orders 仍在）。
- H5/s06 C/D（换引擎后旧对象不可达；`trades[0]` IndexError）。

### 仅静态推断（未运行到）
- H5 的“下次启动回第 1 天”完整 UI 流程（不运行 MainUI，只根据 `MainUI.__init__:298-300`、`Market._load_saved_data`、`destroy_market` 未被调用推断）。
- M5 第 31 天 `IndexError`（未跑满 30 天；只根据 `date_array` 长度 30 与 `date_index` 自增推断）。
- M8 空输入 `Decimal('')` 的 GUI 行为（未运行 MainUI；根据 Python 语义）。
- M10/M11 的启动崩溃路径（当前不可达，静态）。
- H7 若接入 UI 的影响（当前无调用）。
- C4 中“玩家可以移动价格锚点”的具体幅度（s05 未下玩家单；根据限价公式与订单簿不变式推断）。
- `date_array` 含周末、`days_limit=60` 的玩法影响（静态）。

---

## 8. 关键日志节选

完整日志见 `_audit\out_s01.txt` ~ `out_s07.txt`。

### s01 A（C1）
```
trades=3 traded_qty=70 detail=[('7.10', 30), ('7.05', 30), ('7.00', 10)]
[A] bids={'7.00': 20} asks={} current=7.00
[A] orders_in_dict=2 in_book=1 leaked=[('000004', '6.90', 30)]
```

### s01 J（C1 玩家单）
```
trades=2 traded_qty=68400 (correct=100000; 100000-68400=31600 is lost)
buyer: cash=274434.00 freeze_cash=230680.00 untradable=68400
leaked=[('000006', '7.30', 31600)]
after close: buyer freeze_cash=230680.00
```

### s02 A（C2）
```
A after placing resting sell       tradable=500 freeze_stock=500 => total_shares=1000
A after passive fill 300           tradable=200 freeze_stock=200 => total_shares=400
A after passive fill 200           tradable=0   freeze_stock=0   => total_shares=0
expected tradable=500 freeze=0
```

### s03 P1（C3）
```
A pre-close                         tradable=500 freeze_stock=500 => total_shares=1000
A after settle_accounts->settlement tradable=1500 freeze_stock=-500 => total_shares=1000
A with settlement()->settle_accounts tradable=1000 freeze_stock=0
oversell check: A.sell(1500) while true holding is 1000 -> returned True
```

### s04（C3/C4/守恒）
```
[setup] money=164062610100.00 shares=299994700 accounts=50000 engine.time_span=2
[scale] total AI cash=164062610100.00 vs float market cap at 7.22 = 2165961734.00
DAY 0 ... after 300 ticks ... engine: trades=23 trade_qty=37300 trade_value=269306.00
            price current=7.22 high=7.22 low=7.22 trade_min=7.22 trade_max=7.22
... after close_market(): tradable=300115200 freeze_stock=-120500
delta close vs open: money=0.00 shares=0
DAY 1 ... trades=24 trade_qty=48300 ... shares=-1600
DAY 2 ... trades=26 trade_qty=58100 ... shares=-1100
```
（注：s04 的 `[scale]` 两行用的是 `market.accounts` 全部账户——含 master 的 50,000,000 现金和 100,000,000 股；AI-only 数字看 s07：AI cash 164,012,610,100、AI 流通市值 1,443,961,734，比值 113.6×。）

### s05（C4/C2）
```
DAY 0 trades=23 orders=311
  aggressor mixes: BUY fills=0 / SELL fills=37300
  execution prices=[Decimal('7.22')] current changes=0/300
  book: 6 bid levels / 5 ask levels; bids top=7.22x3297400 ... asks top=7.23x33000 ...
  resting qty bids=13164100 asks=120500
  predicted share destruction ... = -0 ; actual = 0 => MATCH
  after close: accounts with freeze_stock<0=67, sum(freeze_stock)=-120500
DAY 1: trades=24 ... BUY fills=1600 ... shares delta=-1600 => MATCH
DAY 2: trades=26 ... BUY fills=1100 ... shares delta=-1100 => MATCH
```

### s06 A/F（H4/H6）
```
fresh engine time_difference=None
call 1/2/3: rows=1 time_array=['2026-01-11 09:30:00']
MainUI filter today=2026-12-14: rows kept=0
time_span=3: ValueError: All arrays must be of the same length
time_span=60: ValueError: minute must be in 0..59
```

### s07（H1/H2/H8/M1）
```
AI shares=199994700 (target 200000000); missing=5300
AI cash total=164012610100.00; avg=3280317.81
cash / AI float market cap = 113.6x
risk=1: 908 lots = 90800 shares, cost=655576 = 20.0% of cash
risk=5: 4543 lots = 454300 shares, cost=3280046 = 100.0% of cash
risk distribution: {1: 32338, 2: 13699, 3: 3962, 4: 0, 5: 0}
`(current - close/close) < -0.07` = 5.64 < -0.07 = False
```

---

## 9. 建议的修复优先级（仅建议，未改源码）

1. **先修 C1/C2/C3**（订单簿与账务正确性）：
   - `add_limit_order` 用 `matched = sum(t['qty'] for t in trades_this_call)`，或把 `_match_price_level` 返回值累加，不要用累计 `trades`；
   - `_match_price_level` 被动卖单只 `freeze_stock -= qty`、`cash += ...`，不再扣 `tradable_stocks`；
   - `close_market()` 先 `engine.settlement()`，再 `settle_accounts()`；`settlement()` 对泄漏订单也要按 `self.orders` 兜底（或彻底禁止泄漏）。
2. **修 C4**：AI 买单限价应至少允许 `current + δ`（或按对手价/盘口定价），卖单允许 `current - δ`，否则市场永远没有主动成交。
3. **修 H1/H2**：去掉 `*15`，把 `invest` 的单位统一（手 vs 股），`num_investors` 与 `amount` 对齐，`range(0, amount)`。
4. **修 H4/H6**：把 `time_span` 统一为 60，`_init_intraday_time_array` 处理小时进位，`get_intra_day_price` 用 `price_dict` 的 key 构造 DataFrame；每天 rollover 后调用 `initialize_data()` 或显式重置 `time_difference`。
5. **修 H5**：`closeEvent` 调用 `market.destroy_market()`；启动时读取 config/accounts；`data.csv` 条件改为 `if keys:`；`date_index` 从存档恢复。
6. **补测试**：把 s01~s07 的核心断言变成 pytest（多档穿透、被动卖、收盘顺序、守恒、价格变动），防止回归。

---

## 10. 审计限制

- 未运行 GUI，所有 UI 相关结论来自代码阅读 + engine/API 级脚本（s06 的假时间戳/DataFrame 是直接调用 `get_intra_day_price`，不是截图）。
- 全市场模拟没有玩家手动单；C1 的玩家单场景是用 s05 实测的第 1 天收盘订单簿重建的单元测试。
- 每天 300 tick 比真实 UI 的约 150 tick 更“活跃”，因此真实 UI 的成交笔数只会更少，不会更多；C4 结论只会更强。
- 未跑满 30 天，M5 的第 31 天越界为静态推断。
- 未验证 `data.pkl`（项目中不存在该文件；实际存在的是 `original_data.pkl` / `running_data.pkl`）。
- 未对 `MainUI` 的 matplotlib/mplfinance 渲染做像素级验证。
