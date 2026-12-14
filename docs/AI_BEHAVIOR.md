# 散户交易行为 → AI 画像映射（V3.1）

> 对应代码：`src/config.py`（画像与参数）、`src/TradingModel.py`（决策/报价/尺寸）、
> `src/Market.py`（账户生成、指数、情绪、订单生命周期）、`src/MarketIndex.py`（大盘指数）、
> `src/TradingAccount.py`（持仓成本/浮盈浮亏）、`src/DealMaker.py`（撮合与用户挂单索引）。
> 统计数据可用 `scripts/analyze_ai.py` 复现。

## 1. 股票散户的典型行为（文献与市场观察总结）

| # | 行为特征 | 说明 / 证据 | 在本系统中的落点 |
|---|---|---|---|
| 1 | **过度交易、高换手** | 散户交易频率远高于机构，交易越频繁收益越差（Barber & Odean, 2000 "Trading Is Hazardous to Your Wealth"）；A 股散户贡献了市场大部分成交量 | 画像 `activity` 高、单笔小、频繁下单；`accounts_per_tick` 采样即交易机会 |
| 2 | **处置效应（卖盈持亏）** | 投资者倾向于卖出盈利股票、继续持有亏损股票（Shefrin & Statman 1985；Odean 1998）；A 股散户尤其明显 | `TradingAccount` 增加持仓成本；`profit_take_pct` + `disposition_sens` 让浮盈越多越倾向卖；`loss_hold_sens` 让亏损时不愿卖 |
| 3 | **注意力驱动** | 有限关注：大涨大跌、新闻、热点、龙虎榜会吸引散户买入；关注度高的股票短期成交放大（有限关注研究） | `attention = f(大盘波动, 个股波动, 是否有消息)`；`attention_sens` 放大该画像的交易活跃度 |
| 4 | **彩票偏好 / 赌博倾向** | 散户偏好高波动、低价、涨停、短期暴富的标的，愿意为小概率大收益付费（博彩型股票研究） | `retail_lottery` 画像：波动越高越激进；`lottery_sens` 提高主动单概率；高频小额 |
| 5 | **羊群效应 / 情绪化** | 跟随大盘、股吧、大 V、身边人；牛市追高、熊市恐慌，情绪与成交互相强化 | `retail_herd`：`index_sens`/`sentiment_sens` 高；大盘/消息决定方向；下跌时 `panic_sens` 恐慌卖出 |
| 6 | **损失厌恶与参考点依赖** | 以买入成本/近期高点为参考点；亏损后风险偏好上升（死扛、越跌越买摊薄），深度亏损叠加下跌则恐慌割肉 | 参考点=持仓均价（`cost_basis`）；`avg_down_sens`（摊薄）、`loss_hold_sens`（死扛）、`panic_pct/panic_sens`（深度亏损+市场下跌时的恐慌） |
| 7 | **过度自信 / 追涨杀跌** | 盈利后更自信、交易更频繁；追逐近期强势股、追涨买入 | `retail_momentum`：`stock_sens` 高、注意力敏感、赚一点就跑；`bias`/`attention_sens` 提升活跃度 |
| 8 | **持仓周期短、小单化** | 散户平均持仓周期短，单笔金额小、下单频繁 | 散户画像 `size_mult` 0.5~0.8、单笔多数 1~2 手；机构画像大单低频形成对比 |
| 9 | **依赖消息面** | 对利好/利空消息反应强烈，消息后短期成交放大 | 偶发「利好/利空」事件（约 0.2 条/天）；消息提升 `attention` 与 `sentiment` |
| 10 | **日内节奏** | 开盘、收盘时段交易更密集（U 型） | `activity_at(progress)` 的 U 型曲线 |

参考：
- [有限关注与散户投资者的交易行为](https://www.nafmii.org.cn/yj/jrscyj/qk/2026/202607/202607/P020260729534091681378.pdf)
- [博彩行为与处置效应相关研究](https://www.nafmii.org.cn/yj/jrscyj/qk/2026/202602/202602/P020260527522347237987.pdf)
- [两亿股民，为什么赚不到钱？](https://www.snai.edu/emba/2026/0817/92199.shtml)
- Barber & Odean (2000), *Trading Is Hazardous to Your Wealth*；Odean (1998), *Are Investors Reluctant to Realize Their Losses?*

## 2. 画像与人数（默认参数）

| 画像 | 人数 | 对应散户特征 | 关键行为 |
|---|---|---|---|
| `retail_momentum` 追涨杀跌 | 14,202 | 过度自信、追涨、注意力驱动 | 追个股/大盘上涨；赚一点就跑；亏了怕继续跌也卖 |
| `retail_disposition` 处置效应型 | 10,429 | 卖盈持亏、参考点依赖 | 浮盈 2% 以上明显更想卖；亏损死扛；中等频率 |
| `retail_lottery` 彩票型 | 6,194 | 彩票偏好、赌博 | 波动越大越激进（93% 主动单）；追大涨；亏了也敢扛 |
| `retail_herd` 羊群/消息型 | 7,591 | 羊群效应、情绪化 | 跟大盘和情绪；牛市追买，下跌时恐慌卖出 |
| `retail_bottom` 抄底摊薄型 | 4,706 | 损失厌恶、越跌越买 | 逆势买入、摊薄成本；反弹到成本附近卖出 |
| `noise` 噪声型 | 4,377 | 非理性随机 | 不看信号，随机买卖 |
| `institution` 机构 | 2,500 | 对照 | 低频、大单、相对理性，不受处置效应主导 |

画像按资产分配：财富前 5% 为机构；其余按上面散户画像权重抽取。

## 3. 决策公式

每个 tick 被采样到的账户：

```
是否动手 = persona.activity × 日内活跃度U(t) × (1 + 0.5 × attention_sens × attention)
attention = clip(|大盘当日涨跌|/0.2% + |个股当日涨跌|/2% + 0.5×有消息)

买入分 score = index_sens·大盘信号 + stock_sens·个股信号 + sentiment_sens·情绪
             + reversion_sens·开盘偏离 + common_reversion_sens·开盘偏离 + bias
             + 散户行为修正
p_buy = 0.5 + 0.5·tanh(1.5·score)
```

散户行为修正（`TradingAccount` 提供持仓均价与浮盈浮亏）：

```
若 浮盈% > profit_take_pct:      score -= disposition_sens × 超出幅度     # 卖盈（处置效应）
若 浮亏% > 0:
    score += loss_hold_sens × 亏损幅度        # 死扛不卖
    score += avg_down_sens  × 亏损幅度        # 越跌越买摊薄
    若 亏损 > panic_pct 且 大盘/个股下跌: score -= panic_sens   # 恐慌割肉
主动单概率 += lottery_sens × 日内波动 × 0.3                       # 彩票偏好
```

报价、数量、流动性约束与订单生命周期沿用 V3（涨跌停默认开 ±10%，防止恐慌盘把价格打到 0）。

## 4. 订单生命周期

- 引擎维护 `user_orders`；AI 按画像 `cancel_p` 概率管理已有委托；
- `chase_p` 概率「撤单 → 按最新行情重挂剩余数量」，否则直接撤；
- 挂单总量上限 15,000 笔，超过后每 tick 撤最老的一批。

## 5. 一个交易日的实测（默认参数，seed=20261214）

| 指标 | 数值 |
|---|---|
| 采样 / 实际下单 | 224,999 / 45,152（20.1%） |
| 日内活跃度（每 20%） | 10,860 / 8,148 / 7,734 / 7,872 / 10,538（U 型） |
| 关注度分组下单 | 低关注 2,850 / 中 10,933 / 高 31,369（高关注明显更活跃） |
| 画像下单 | 追涨 16,088、处置型 8,869、羊群 6,972、彩票 6,557、抄底 2,141、噪声 3,900、机构 625 |
| 主动单占比 | 43%~93%（彩票型最高） |
| 平均手数 | 散户 1.2~1.7 手，机构 14.6 手 |
| 处置效应 | 全部卖出中 **41.9% 是浮盈卖出**；卖出时平均浮盈 -0.10%（接近成本线，符合"赚一点就跑"） |
| 撤单 / 追价 | 315 / 80 |
| 成交 | 29,943 笔 / 348.8 万股 / 2,451 万元 · 换手率 **1.16%** |
| 大盘 | 3200.00 → 3198.36（-0.051%），单 tick 最大 0.0200%（未超限） |
| 个股 | 开 7.05 高 7.09 低 6.76 收 7.07（+0.28%），116/150 tick 变价 |
| 守恒 | 货币 Δ=0、股票 Δ=0、无负值账户、收盘冻结全清 |

> 价格在盘中出现 -4% 的恐慌下探后收回，是「羊群/追涨画像集中卖出 + 抄底画像接盘」的结果；
> 已用 ±10% 涨跌停兜底，避免订单流把价格打到极端。

## 6. 调参入口（`src/config.py`）

| 想调什么 | 参数 |
|---|---|
| 画像比例 | `retail_mix`、`institution_fraction` |
| 交易频率 | `accounts_per_tick`、各画像 `activity` |
| 追涨/羊群强度 | `index_sens`、`stock_sens`、`sentiment_sens`、`reversion_sens` |
| 注意力 | `attention_sens`（活跃度放大）、`attention` 计算见 `Market._build_context` |
| 处置效应 | `profit_take_pct`、`disposition_sens`、`loss_hold_sens` |
| 亏损行为 | `avg_down_sens`（摊薄）、`panic_pct`、`panic_sens`（恐慌） |
| 彩票偏好 | `lottery_sens` |
| 单笔仓位/冲击 | `size_pct_base`、`size_mult`、`max_order_depth_ratio` |
| 撤单/追价 | `cancel_p`、`chase_p`、`max_orders`、`max_open_orders` |
| 涨跌停 | `enforce_price_limit`、`price_limit_pct`（按**昨收**计算，±10%） |
| 报价跟随 | `reference_ema_alpha`（参考价 EMA 速度）、`common_reversion_sens`、`daily_anchor_sens`、`stale_order_pct`、`stale_manage_prob`（过期报价撤单/重挂） |
| 大盘/情绪/消息 | `index_tick_pct`、`index_base`、`sentiment_*`、`news_prob_per_tick` |

## 7. 已知简化

- 没有真正的持仓周期模型（持有几天由行为概率隐式决定）；
- 参考点只用持仓均价，没有用「近期高点/整数关口/买入日高点」；
- 没有过度自信的赢家/输家状态转移（例如连续盈利后交易更频繁），只有注意力与情绪；
- 单标的，无法体现「散户在热门股之间轮动」；
- 消息只有利好/利空两类、无文本语义；社交/股吧式羊群用大盘与情绪近似。

## 8. 每日涨跌停与 AI 报价跟随（V3.4）

### 涨跌停

- 每个交易日以**昨收**为基准：`涨停 = round(昨收×1.10, 2)`、`跌停 = round(昨收×0.90, 2)`，
  四舍五入到分（昨收 7.05 → 涨停 7.76 / 跌停 6.35；次日昨收 7.50 → 8.25 / 6.75）。
- **引擎层强制**：任何超出区间的限价单直接拒单（玩家与 AI 一样），成交价不会越过涨跌停；
  下一交易日按新昨收重算。
- UI 顶部显示「涨停 x / 跌停 y」，触及边界时高亮；玩家超价下单会被拒绝并提示区间。

### AI 报价为什么围绕最新价而不是开盘价

旧逻辑的锚是当日开盘价：玩家把价格推高后，AI 的均值回归会强烈反向（往开盘价拉），
且老委托很少撤，盘口长期堆在开盘价附近。新版做了三件事：

1. **参考价自适应**：AI 的参考价 `reference_price` 用 EMA 跟随最新成交价
   （`reference_ema_alpha=0.035`，约 20~25 个 tick 跟上新价位），不再固定在开盘价；
2. **日级锚定只防极端**：保留相对昨收的回归项（`daily_anchor_sens`），主要防止一路打到涨跌停；
3. **过期报价优先重挂**：挂单价离现价超过 `stale_order_pct`（1.2%）视为过期，
   AI 优先撤掉并（按画像概率）按最新行情重挂，使五档报价迁到新价位。

实测（5 万账户，玩家连续买入把价格从 ~7.0 拉到 7.13）：

| 指标 | 数值 |
|---|---|
| 现价 | 7.13 |
| 卖五档 | 7.13 / 7.14 / 7.15 / 7.16 / 7.17（对现价平均偏离 0.28%） |
| 全簿挂单 | 1,541 笔，100% 在现价 ±1% 内，中位偏离 0.14% |
| 20 个 tick 不再买入后 | 价格在 7.00 附近重新找到平衡 |

> 想让价格被推高后更「黏」或更活，可调 `common_reversion_sens`、`daily_anchor_sens`、
> `reference_ema_alpha`、`stale_order_pct`。
