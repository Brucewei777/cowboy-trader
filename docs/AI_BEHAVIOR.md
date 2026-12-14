# 散户交易行为 → AI 画像与风险分类（V3.6）

> 对应代码：`src/config.py`（画像/风险映射/参数）、`src/TradingModel.py`（决策/报价/尺寸）、
> `src/Market.py`（账户生成、指数、情绪、订单生命周期）、`src/MarketIndex.py`（大盘指数）、
> `src/TradingAccount.py`（持仓成本/浮盈浮亏）、`src/DealMaker.py`（撮合、VWAP、涨跌停）。
> 统计数据可用 `scripts/analyze_ai.py` 和 `scripts/run_sim.py` 复现。

## 1. 股票散户的典型行为（文献与市场观察总结）

| # | 行为特征 | 说明 / 证据 | 在本系统中的落点 |
|---|---|---|---|
| 1 | **过度交易、高换手** | 散户交易频率远高于机构，交易越频繁收益越差（Barber & Odean, 2000）；A 股散户贡献了大部分成交量 | 画像 `activity` 高、单笔小、频繁下单；`accounts_per_tick` 采样即交易机会 |
| 2 | **处置效应（卖盈持亏）** | 投资者倾向于卖出盈利股票、继续持有亏损股票（Shefrin & Statman 1985；Odean 1998） | `TradingAccount` 持仓成本；`profit_take_pct` + `disposition_sens`；`loss_hold_sens` |
| 3 | **注意力驱动** | 有限关注：大涨大跌、新闻、热点吸引散户；高关注股票短期成交放大 | `attention = f(大盘波动, 个股波动, 是否有消息)`；`attention_sens` 放大活跃度 |
| 4 | **彩票偏好 / 赌博倾向** | 散户偏好高波动、低价、涨停、短期暴富的标的 | `retail_lottery`：波动越高越激进；`lottery_sens` 提高主动单概率 |
| 5 | **羊群效应 / 情绪化** | 跟随大盘、股吧、大 V；牛市追高、熊市恐慌 | `retail_herd`：`index_sens`/`sentiment_sens` 高；下跌时 `panic_sens` 恐慌卖出 |
| 6 | **损失厌恶与参考点依赖** | 以买入成本/近期高点为参考点；亏损后死扛、越跌越买摊薄，深度亏损叠加下跌则恐慌割肉 | 参考点=持仓均价；`avg_down_sens`、`loss_hold_sens`、`panic_pct/panic_sens` |
| 7 | **过度自信 / 追涨杀跌** | 追逐近期强势股、追涨买入；赚一点就跑 | `retail_momentum`：`stock_sens` 高、注意力敏感、`disposition_sens` |
| 8 | **持仓周期短、小单化** | 散户平均持仓周期短，单笔金额小、下单频繁 | 散户 `size_mult` 0.6~0.8、单笔多数 1~2 手；机构大单低频形成对比 |
| 9 | **依赖消息面** | 对利好/利空反应强烈，消息后短期成交放大 | 偶发「利好/利空」事件；提升 `attention` 与 `sentiment` |
| 10 | **日内节奏** | 开盘、收盘时段交易更密集（U 型） | `activity_at(progress)` 的 U 型曲线 |
| 11 | **日内短线投机（围绕当日均价）** | 一部分活跃交易者盯着当日均价（VWAP）做短线：低于均价买、高于均价卖，赚小差价 | 仅 `day_trader` 画像有 `vwap_sens`，参考 `engine.vwap`；不是全局规则 |

参考：
- [有限关注与散户投资者的交易行为](https://www.nafmii.org.cn/yj/jrscyj/qk/2026/202607/202607/P020260729534091681378.pdf)
- [博彩行为与处置效应相关研究](https://www.nafmii.org.cn/yj/jrscyj/qk/2026/202602/202602/P020260527522347237987.pdf)
- [两亿股民，为什么赚不到钱？](https://www.snai.edu/emba/2026/0817/92199.shtml)
- Barber & Odean (2000), *Trading Is Hazardous to Your Wealth*；Odean (1998), *Are Investors Reluctant to Realize Their Losses?*

## 2. 风险偏好分类（1~5 档）与画像

每个 AI 账户先由 `TradingAccount.cal_risk_prefer(price)` 按总资产确定 **风险偏好 1~5**
（1=保守，5=激进）。默认 5 万账户的分布：

| 风险档 | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| 账户数 | 843 | 2,647 | 6,045 | 17,417 | 23,047 |
| 类型 | 保守 | 稳健偏保守 | 稳健 | 进取 | 激进 |
| 画像分配 | value 60%、disposition 40% | value 40%、disposition 35%、bottom 25% | herd 35%、disposition 25%、momentum 25%、noise 15% | day_trader 32%、momentum 25%、contrarian 25%、lottery 18% | day_trader 38%、lottery 28%、momentum 34% |

- **机构**：按总资产从高到低取前 5%（2,500 户），单独画像 `institution`，覆盖风险分类；
- 其余账户按上表的风险档画像权重用固定随机种子抽取，映射表在 `config.risk_persona_mix`。

**画像与逻辑（默认 seed=20261214，`analyze_ai.py` 实测人数）**

| 画像 | 人数 | 风险中位 | 交易逻辑 |
|---|---|---|---|
| `day_trader` 日内 VWAP 短线 | 13,781 | 5 | **唯一使用当日 VWAP 的画像**：价格低于均价买、高于均价卖（`vwap_sens=-1.8`）；高频小单、快进快出、止损止盈快 |
| `retail_momentum` 追涨杀跌 | 13,222 | 5 | 追个股/大盘上涨；赚一点就跑；亏了也怕继续跌 |
| `retail_lottery` 彩票型 | 9,135 | 5 | 波动越大越激进（主动单约 54%）；追大涨；小单高频 |
| `retail_contrarian` 短线反转 | 4,119 | 4 | 相对短周期参考价（EMA）涨了卖、跌了买；不完全等同于 VWAP 短线 |
| `retail_disposition` 处置效应型 | 2,438 | 3 | 浮盈越高越想卖（`disposition_sens=2.0` 最高）；亏损死扛 |
| `retail_herd` 羊群/消息型 | 1,990 | 3 | 跟大盘和情绪；下跌时恐慌卖出 |
| `value` 价值型 | 1,265 | 2 | 低频、偏被动、相对慢速参考价逆向、单笔偏大 |
| `noise` 噪声型 | 960 | 3 | 不看市场信号，但同样按自身盈亏调整买卖 |
| `retail_bottom` 抄底摊薄型 | 589 | 2 | 越跌越买摊薄成本；反弹到成本附近卖出 |
| `institution` 机构 | 2,500 | 4 | 财富前 5%，低频、大单（中位约 20 手）、相对理性 |

> 「围绕当日均价短线炒作」只由 `day_trader`（约 27.6% 的账户、因为高频而占约 44% 的订单）承担；
> 其他画像各有自己的逻辑，没有任何一条全局的「价格锚」。
> 玩家初始持有 100 万股（初始现金 5000 万元）；其余 2.99 亿股全部分散在 5 万 AI 账户中（总股本 3 亿股）。

## 3. 决策公式（纯订单流）

每个 tick 被采样到的账户：

```
是否动手 = persona.activity × 日内活跃度U(t) × (1 + 0.5 × attention_sens × attention)
attention = clip(|大盘当日涨跌|/0.2% + |个股当日涨跌|/2% + 0.5×有消息)

买入分 score = index_sens·大盘信号 + stock_sens·个股信号 + sentiment_sens·情绪
             + reversion_sens·(价格相对 EMA 参考价的偏离)
             + vwap_sens·(价格相对当日 VWAP 的偏离)
             + bias
             + 散户行为修正
p_buy = 0.5 + 0.5·tanh(1.5·score)
```

- **没有全局回归项**：`common_reversion_sens`、`daily_anchor_sens` 已删除；成交价只由订单簿撮合产生。
- `reference_price`（EMA，`reference_ema_alpha=0.003`）只作为各画像自己的短线动量/反转参考；
- `vwap = 当日成交额 / 当日成交量`，仅 `day_trader` 的 `vwap_sens` 使用；
- 主动单概率：`persona.aggressive`（0.18~0.35）+ 彩票偏好×波动×0.3 + 0.08|个股信号| + 0.05|情绪| + 0.05|大盘|，
  实测全市场主动单约 43%。

盈亏评估（`TradingAccount` 提供持仓均价与浮盈浮亏；**每个 AI 都会评估自己的盈亏**）：

```
若 浮盈% > 0:
    profit_factor = min(浮盈% / (2 × profit_take_pct), 4)        # 浮盈越高，因子越大（连续单调）
    score -= (disposition_sens + universal_profit_sell) × profit_factor   # 盈利越高越想卖
若 浮亏% > 0:
    loss_factor = min(|浮亏%| / 10, 3)                            # 亏 10% 记 1，亏得越多买得越猛
    score += loss_hold_sens × min(loss_factor, 1)                 # 死扛不卖
    score += (avg_down_sens + universal_loss_buy) × loss_factor   # 亏得越多越想买
    若 |浮亏%| > panic_pct 且 大盘/个股下跌: score -= panic_sens   # 恐慌割肉（可压过买入项）
主动单概率 += lottery_sens × 日内波动 × 0.3                       # 彩票偏好
```

- 基础强度：`universal_profit_sell=0.6`、`universal_loss_buy=0.5`——即使画像本身 `disposition_sens`/`avg_down_sens`
  很低（如机构 0.3/0.2、价值 0.4/1.0），也会随浮盈增加而更想卖、随浮亏加深而更想买；
- 画像差异只体现在强度上：处置型/追涨型的卖出敏感度更高，抄底型的买入敏感度更高；
- 盈利因子上限 4、亏损因子上限 3，避免极端值把概率完全锁死。

涨跌停（按昨收 ±10%，引擎层强制拒单/限价）仍在，属于交易所规则，不是价格锚。
报价、数量、流动性约束与订单生命周期沿用 V3。

## 4. 订单生命周期

- 引擎维护 `user_orders`；AI 按画像 `cancel_p` 概率管理已有委托；
- `chase_p` 概率「撤单 → 按最新行情重挂剩余数量」，否则直接撤；
- 挂单离现价超过 `stale_order_pct`（1.2%）视为过期，优先撤/重挂，让盘口跟上最新价；
- 挂单总量上限 15,000 笔，超过后每 tick 撤最老的一批。

## 5. 实测（默认参数，seed=20261214）

> V3.11/V3.12 起：每 tick 1 秒、`ticks_per_day=1800`、`accounts_per_tick=125`（全天约 22.5 万次采样，与旧版一致），
> 一个交易日 = 真实 30 分钟（09:30–10:00）；分时图每 10 tick（10 秒）才形成 1 个固定点 + 1 根量柱。
> 下列为 1800 tick 重标定后的实测。

**一个交易日（`analyze_ai.py`，开 7.05 收 7.07，涨 0.28%；大盘 +0.335%）**

| 指标 | 数值 |
|---|---|
| 采样 / 实际下单 | 224,983 / 55,552（24.7%） |
| 日内活跃度（每 20% 时段） | 24,418 / 2,779 / 2,793 / 2,737 / 22,825（开盘/收盘集中、中间清淡） |
| 画像下单 | 日内短线 24,274、追涨 13,101、彩票 8,536、反转 3,567、处置 2,225、羊群 1,849、噪声 905、机构 539、价值 290、抄底 266 |
| 日内短线行为 | 当日价格多在均价上方：卖 15,339 / 买 8,935；主动占比 50% |
| 主动单占比 | 全市场约 43.8%（彩票 54% 最高，价值 27% / 抄底 28% 最低） |
| 平均手数 | 散户 1.1~1.8 手，机构约 20.4 手 |
| 处置效应 | 全部卖出中 76.0% 是浮盈卖出；卖出时平均浮盈 +0.21%（上涨日） |
| 成交 | 34,794 笔 / 437.0 万股 / 3,087 万元 · 换手率 **1.46%** |
| 大盘 | 3200.00 → 3210.71（+0.335%），单 tick 最大 0.0200% |
| 守恒 | 货币 Δ=0、股票 Δ=0、无负值账户、收盘冻结全清 |

**连续 3 个交易日（`run_sim.py --days 3`）**

| 天 | 开 | 高 | 低 | 收 | 涨跌 | 振幅 | 成交笔数 | 换手 |
|---|---|---|---|---|---|---|---|---|
| 1 | 7.05 | 7.09 | 7.01 | 7.07 | +0.28% | 1.13% | 34,794 | 1.46% |
| 2 | 7.07 | 7.31 | 7.06 | 7.13 | +0.85% | 3.54% | 36,599 | 1.53% |
| 3 | 7.13 | 7.14 | 6.70 | 7.07 | -0.84% | 6.17% | 35,586 | 1.52% |

> 第 3 天大盘 -0.68%、情绪 -0.79，价格盘中下探 6.70（跌停 6.42），
> 随亏损扩大，各画像的「越跌越买」项与抄底盘承接，价格收回到 7.07（-0.84%）。
> 加入「所有人评估盈亏（盈利越卖、亏损越买）」后，3 天波动明显收敛（前一版为
> +0.71% / +10.00% 涨停 / -5.89%），涨停/跌停仍可能出现，但需要更强的订单流极值。
> 玩家初始持股改为 100 万股后（其余 2.99 亿股分散给 AI），AI 持仓中位/均值上升、单笔略大，
> 换手率由约 1.27% 升到 1.46%~1.53%，市场依旧稳定。
> 纯订单流下没有锚；指数每 tick ±0.02% 规则不变。

## 6. 调参入口（`src/config.py`）

| 想调什么 | 参数 |
|---|---|
| 风险→画像分配 | `risk_persona_mix`、`institution_fraction` |
| tick 密度 / 分时粒度 | `ticks_per_day`（1800）、`accounts_per_tick`（125）、`chart_point_ticks`（10）、`ticks_per_frame`（1）、`ui_timer_ms`（1000）、`day_real_seconds`（1800） |
| 日内节奏 | `activity_open_minutes` / `activity_close_minutes`（5/5 分钟）、`activity_open_boost` / `activity_close_boost`（2.2）、`activity_mid`（0.20） |
| 涨跌停行为 | `limit_up_activity`（0.10）、`limit_chase_prob`（0.10）、`limit_down_activity`（0.40）、`limit_dip_prob`（0.45）；画像 `chase_high_sens`、`dip_buy_sens` |
| 交易频率 | `accounts_per_tick`、各画像 `activity` |
| 追涨/羊群强度 | `index_sens`、`stock_sens`、`sentiment_sens`、`reversion_sens` |
| 日内 VWAP 短线 | `day_trader` 的 `vwap_sens`、`vwap_dev_scale`、`activity`，以及 `risk_persona_mix` 中 day_trader 权重 |
| 参考价 EMA | `reference_ema_alpha`（只是各画像短线信号的参考，不是全局锚） |
| 注意力 | `attention_sens`、`Market._build_context` |
| 处置效应 | `profit_take_pct`、`disposition_sens`、`loss_hold_sens` |
| 所有 AI 评估自身盈亏 | `universal_profit_sell`（0.6）、`universal_loss_buy`（0.5）；盈利因子上限 4、亏损因子上限 3 |
| 亏损行为 | `avg_down_sens`（摊薄）、`panic_pct`、`panic_sens`（恐慌） |
| 彩票偏好 | `lottery_sens` |
| 单笔仓位/冲击 | `size_pct_base`、`size_mult`、`max_order_depth_ratio` |
| 撤单/追价 | `cancel_p`、`chase_p`、`max_orders`、`max_open_orders` |
| 过期报价重挂 | `stale_order_pct`、`stale_manage_prob` |
| 涨跌停 | `enforce_price_limit`、`price_limit_pct`（按**昨收**计算，±10%） |
| 大盘/情绪/消息 | `index_tick_pct`、`index_base`、`sentiment_*`、`news_prob_per_tick` |

## 7. 已知简化

- 风险偏好由总资产推导（不是问卷），同一风险档内再按画像权重随机分配；
- `retail_contrarian`/`value` 的参考价是 EMA 而非基本面估值，但它们只占少数账户；
- **T+1**：当日买入的股票当日不可卖，所以 `day_trader` 的「日内」是围绕现有可卖底仓与当日买入做 VWAP 高抛低吸，不是真正的 T+0；
- 没有真正的持仓周期模型（持有几天由行为概率隐式决定）；
- 参考点只用持仓均价，没有用「近期高点/整数关口/买入日高点」；
- 单标的，无法体现「散户在热门股之间轮动」；
- 消息只有利好/利空两类、无文本语义；社交/股吧式羊群用大盘与情绪近似。

## 8. 每日涨跌停与报价跟随（V3.4 起，V3.6 保持）

### 涨跌停

- 每个交易日以**昨收**为基准：`涨停 = round(昨收×1.10, 2)`、`跌停 = round(昨收×0.90, 2)`，
  四舍五入到分（昨收 7.05 → 涨停 7.76 / 跌停 6.35；次日昨收 7.50 → 8.25 / 6.75）。
- **引擎层强制**：任何超出区间的限价单直接拒单（玩家与 AI 一样），成交价不会越过涨跌停；
  下一交易日按新昨收重算。
- UI 顶部显示「涨停 x / 跌停 y」，触及边界时高亮；玩家超价下单会被拒绝并提示区间。

### 报价为什么围绕最新价

报价跟随与价格锚是两件事：

1. 参考价 EMA（`reference_ema_alpha`）让各画像的短线信号跟随最新价，而非死守开盘价；
2. 过期报价优先撤单/重挂（`stale_order_pct`、`stale_manage_prob`）让老委托不长期堆在旧价位。

实测（5 万账户，玩家连续买入把价格从 ~7.0 拉到 7.48）：

| 指标 | 数值 |
|---|---|
| 现价 | 7.48（涨停 7.69 / 跌停 6.29） |
| 卖五档 | 7.49 / 7.50 / 7.51 / 7.52（对现价平均偏离 0.33%） |
| 买五档 | 7.44 / 7.45 / 7.46 / 7.47 / 7.48（对现价平均偏离 0.27%） |

> 这些是 AI 的**报价行为**（挂单跟着现价走），不是撮合改价；价格本身仍只由成交决定。

## 9. 日内节奏与涨跌停行为（V3.13）

### 日内节奏：开盘/收盘前 5 分钟活跃，其余清淡

`TradingModel._build_activity_curve()` 不再用指数衰减的 U 型，而是显式窗口（按全天均值=1 归一）：

```
progress < 5/30             → activity_open_boost  (2.2)
progress > 25/30            → activity_close_boost (2.2)
其余（中间 20 分钟）         → activity_mid         (0.20)
```

- 归一后开盘/收盘窗口约为均值的 2.5 倍，中间时段约为均值的 0.23 倍（相差约 11 倍）；
- 实测（第 1 天，订单数按 5 分钟分段）：
  **23,879 / 2,668 / 2,306 / 2,275 / 2,377 / 22,325**；
- `analyze_ai.py` 每 20% 时段：**24,466 / 2,731 / 2,717 / 2,786 / 22,403**。

### 涨停：交易 AI 大幅减少 + 看好后市时追高

`TradingModel.decide()` 检测到 `当前价 >= 涨停价` 时：

1. **普通交易被大幅压缩**：参与概率 × `limit_up_activity=0.10`；
2. **追高**：先算「看好程度」
   `outlook = 0.6×情绪 + 0.5×大盘信号 + 0.3×个股信号`，`bullish = 0.5 + 0.5·tanh(1.5·outlook)`；
   追高概率 = `chase_high_sens × limit_chase_prob(0.10) × bullish`。命中则以**涨停价**下买单（排队等卖盘）。
   - 追高倾向：彩票 1.0、追涨 0.8、羊群 0.4、机构 0.2、噪声 0.15、日内短线 0.1、处置 0.1、价值 0.05、抄底/反转 0；
3. 追高者之外，剩下的普通参与者可能继续持有/卖出（如浮盈兑现），但数量很少。

实测：

| 场景 | 结果 |
|---|---|
| 强制涨停后 400 tick（用玩家买单把价格封在涨停） | 总委托 2,310 笔 ≈ **5.8 笔/tick**（平时约 31 笔/tick，约 **19%**）；其中追高 2,016 笔（87%）；买 2,044 / 卖 266 |
| 追高画像分布 | 追涨 1,001、彩票 839、日内短线 246、羊群 87、机构 55、处置 37、反转 21、噪声 14、价值 10 |

> 「看好后市」体现为情绪/大盘/个股越强，追高概率越高；市场悲观时追高概率显著下降
> （见测试 `test_limit_up_reduces_participation_and_bullish_chasers_buy`）。
> 加入 V3.14 的普遍盈亏评估后，自然行情 3 天未触及涨停（波动收敛），但极端订单流仍可封板。

### 跌停：整体偏淡，但投机者抄底

`TradingModel.decide()` 检测到 `当前价 <= 跌停价` 时：

1. **普通交易压缩**：参与概率 × `limit_down_activity=0.40`；
2. **抄底**：概率 = `dip_buy_sens × limit_dip_prob(0.45)`；命中则以**跌停价上方 1~3 个 tick** 挂买单
   （愿意出略高价抢筹，尝试把价格从跌停价抬起来）。
   - 抄底倾向：抄底 1.0、价值 0.8、反转 0.7、日内短线 0.6、机构 0.5、彩票 0.3、处置 0.2、噪声 0.15、羊群 0.1、追涨 0；
3. 其余参与者多为卖出/观望，但卖单在跌停价排队，成交主要被抄底盘接走。

实测（玩家先用大卖单把价格砸到跌停 6.35，再观察 400 tick）：

| 指标 | 数值 |
|---|---|
| 跌停状态 | 229 tick |
| 委托 | 4,920 笔（≈21.5 笔/tick） |
| 买 / 卖 | **4,871 / 49**（买入占 99%） |
| 其中抄底单 | 4,353 笔 |
| 抄底画像 | 日内短线 2,289、彩票 780、反转 705、机构 318、价值 267、追涨 157、抄底 152、处置 146、羊群 66、噪声 40 |
| 价格 | 6.35 → 6.78（400 tick 后明显离开跌停价） |

> 注：跌停时「抄底」由 `day_trader`（低于 VWAP 买）、`retail_contrarian`/`value`/`retail_bottom`（逆向/价值/摊薄）
> 和 `institution` 等共同完成；V3.14 后，其余画像也因浮亏加深而偏向买入，因此跌停被撬开的力度更强。
> 仍全部是订单行为，价格仍由撮合产生。

## 10. 每个 AI 的盈亏评估（V3.14）

### 规则

每个 AI 在每次决策前都用自己的**持仓成本 vs 现价**计算浮盈/浮亏（`TradingAccount.unrealized_pnl_pct`），
并把结果连续地映射成买卖倾向：

| 状态 | 公式（score 修正） | 含义 |
|---|---|---|
| 浮盈 > 0 | `score -= (disposition_sens + 0.6) × min(浮盈% / (2×profit_take_pct), 4)` | 盈利越高 → 抛售意愿越强 |
| 浮亏 > 0 | `score += (avg_down_sens + 0.5) × min(|浮亏%|/10, 3)` | 亏得越多 → 买入意愿越强 |
| 浮亏 > 0 | `score += loss_hold_sens × min(|浮亏%|/10, 1)` | 死扛不卖（买入倾向） |
| 浮亏 > panic_pct 且市场下跌 | `score -= panic_sens` | 恐慌割肉可以压过买入项 |

- `universal_profit_sell=0.6`、`universal_loss_buy=0.5` 是所有画像共有的基础强度——**不存在不看盈亏的 AI**；
  画像的 `disposition_sens` / `avg_down_sens` 只是在此基础上加强或减弱；
- 卖出/买入倾向随浮盈/浮亏**单调递增**，并设置上限（盈利因子 4、亏损因子 3）避免概率被完全锁死；
- `profit_take_pct` 现在是「盈利因子的参考尺度」（浮盈达到 2× 该值时卖出因子满 1，之后继续增大到 4）。

### 实测（中性市场信号，只看自身盈亏；3000 次决策）

| 画像 | 盈利 1% 卖出% | 盈利 5% 卖出% | 亏损 2% 买入% | 亏损 10% 买入% |
|---|---|---|---|---|
| retail_momentum | 70.6 | 99.0 | 66.9 | 91.8 |
| retail_disposition | 88.7 | 100.0 | 80.4 | 100.0 |
| retail_lottery | 46.6 | 66.3 | 75.2 | 99.8 |
| retail_herd | 67.6 | 97.0 | 57.7 | 87.0 |
| retail_bottom | 58.8 | 92.7 | 86.2 | 100.0 |
| retail_contrarian | 67.7 | 98.6 | 69.6 | 99.6 |
| value | 50.0 | 64.5 | 78.3 | 100.0 |
| noise | 57.9 | 76.5 | 62.6 | 94.2 |
| day_trader | 71.7 | 99.0 | 58.9 | 89.6 |
| institution | 55.2 | 63.3 | 64.0 | 99.3 |

> 所有画像都满足：浮盈越高卖出比例越高、浮亏越深买入比例越高；
> 画像之间只差**强度**（处置型/追涨型更怕利润回吐，抄底型/价值型更愿意逆势加仓）。
> 对应测试：`test_every_persona_sells_more_when_profit_is_higher`、
> `test_every_persona_buys_more_when_loss_is_deeper`、`test_profit_sell_and_loss_buy_are_monotonic`。

