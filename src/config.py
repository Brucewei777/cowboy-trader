# -*- coding: utf-8 -*-
"""集中配置：市场、账户、AI 行为画像、大盘指数、交易时间等所有可调参数。

升级原则：所有「魔法数字」只允许出现在本文件；其他模块必须从 MarketConfig 读取。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Dict, Tuple


def D(value) -> Decimal:
    """把 int/float/str/Decimal 统一转成 Decimal（经 str，避免 float 二进制误差）。"""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


@dataclass(frozen=True)
class PersonaSpec:
    """一类 AI 交易者的行为参数。"""

    name: str
    activity: float          # 被采样到时「真的动手」的概率（不是每次都下单）
    index_sens: float        # 对大盘涨跌的敏感度（正=追涨，负=抄底/反向）
    stock_sens: float        # 对个股当日涨跌的敏感度
    sentiment_sens: float    # 对市场情绪（消息面）敏感度
    reversion_sens: float    # 对「现价偏离开盘价」的敏感度（正=顺势，负=均值回归）
    bias: float              # 基础买/卖偏向（logit 里的常数项）
    size_mult: float         # 单笔仓位倍数（相对风险档位基准）
    aggressive: float        # 基础主动单概率
    aggr_ticks: int          # 主动单最多穿几档
    passive_ticks: int       # 被动单离现价几档
    cancel_p: float          # 每 tick 管理已有委托的概率
    chase_p: float           # 管理委托时选择「撤单追价」的概率（否则直接撤掉）
    max_orders: int          # 同时挂单数量上限
    # ---- 散户行为特征 ----
    attention_sens: float = 0.0    # 注意力/情绪放大程度：大盘/个股大波动、消息时更活跃
    profit_take_pct: float = 5.0   # 浮盈超过该百分比后更容易卖出（处置效应）
    disposition_sens: float = 0.0  # 处置效应强度：卖盈倾向
    loss_hold_sens: float = 0.0    # 亏损时死扛（降低卖出倾向）
    avg_down_sens: float = 0.0     # 亏损时加仓摊薄的倾向
    panic_sens: float = 0.0        # 亏损 + 市场下跌时的恐慌卖出强度
    panic_pct: float = 8.0         # 亏损超过该百分比才可能恐慌
    lottery_sens: float = 0.0      # 彩票偏好：波动/大涨时更激进
    vwap_sens: float = 0.0         # 日内短线投机：相对当日 VWAP 的敏感度（负=低于均价买、高于均价卖）
    chase_high_sens: float = 0.0   # 涨停追高倾向：看好后市时，是否愿意在涨停价继续买入
    dip_buy_sens: float = 0.0      # 跌停抄底倾向：跌停时是否愿意在跌停价买入


DEFAULT_PERSONAS = (
    # 追涨杀跌：追近期强势、对消息和情绪敏感、赚一点就跑、亏了也跑（怕继续跌）
    PersonaSpec("retail_momentum", activity=0.18, index_sens=0.3, stock_sens=0.5,
                sentiment_sens=0.4, reversion_sens=0.2, bias=0.05, size_mult=0.8,
                aggressive=0.25, aggr_ticks=2, passive_ticks=2,
                cancel_p=0.08, chase_p=0.30, max_orders=3,
                attention_sens=0.6, profit_take_pct=3.0, disposition_sens=1.2,
                loss_hold_sens=0.3, avg_down_sens=0.0, panic_sens=0.4,
                panic_pct=5.0, lottery_sens=0.3, chase_high_sens=0.8, dip_buy_sens=0.0),
    # 处置效应：赚一点就卖、亏了死扛（卖盈持亏），交易频率中等
    PersonaSpec("retail_disposition", activity=0.18, index_sens=0.2, stock_sens=0.3,
                sentiment_sens=0.3, reversion_sens=-0.2, bias=0.0, size_mult=0.8,
                aggressive=0.22, aggr_ticks=1, passive_ticks=2,
                cancel_p=0.10, chase_p=0.20, max_orders=3,
                attention_sens=0.3, profit_take_pct=2.0, disposition_sens=2.0,
                loss_hold_sens=1.5, avg_down_sens=0.2, panic_sens=0.3,
                panic_pct=8.0, lottery_sens=0.1, chase_high_sens=0.1, dip_buy_sens=0.2),
    # 彩票型/赌博型：偏好高波动、追大涨、频繁小额、亏了也敢扛
    PersonaSpec("retail_lottery", activity=0.16, index_sens=0.15, stock_sens=0.4,
                sentiment_sens=0.3, reversion_sens=0.15, bias=0.10, size_mult=0.6,
                aggressive=0.32, aggr_ticks=2, passive_ticks=2,
                cancel_p=0.12, chase_p=0.35, max_orders=3,
                attention_sens=0.8, profit_take_pct=8.0, disposition_sens=0.5,
                loss_hold_sens=0.9, avg_down_sens=0.3, panic_sens=0.8,
                panic_pct=10.0, lottery_sens=1.0, chase_high_sens=1.0, dip_buy_sens=0.3),
    # 羊群/消息型：跟着大盘和情绪走，牛市追买、跌时恐慌卖
    PersonaSpec("retail_herd", activity=0.16, index_sens=0.5, stock_sens=0.4,
                sentiment_sens=0.5, reversion_sens=0.2, bias=0.0, size_mult=0.8,
                aggressive=0.25, aggr_ticks=2, passive_ticks=2,
                cancel_p=0.08, chase_p=0.25, max_orders=3,
                attention_sens=0.6, profit_take_pct=3.0, disposition_sens=0.8,
                loss_hold_sens=0.2, avg_down_sens=0.0, panic_sens=1.2,
                panic_pct=4.0, lottery_sens=0.2, chase_high_sens=0.4, dip_buy_sens=0.1),
    # 抄底型：越跌越买、摊薄成本，反弹到成本附近就卖（也是处置效应）
    PersonaSpec("retail_bottom", activity=0.10, index_sens=-0.3, stock_sens=-0.7,
                sentiment_sens=-0.3, reversion_sens=-1.2, bias=0.05, size_mult=1.0,
                aggressive=0.18, aggr_ticks=1, passive_ticks=3,
                cancel_p=0.06, chase_p=0.10, max_orders=4,
                attention_sens=0.2, profit_take_pct=5.0, disposition_sens=1.0,
                loss_hold_sens=0.8, avg_down_sens=1.5, panic_sens=0.2,
                panic_pct=12.0, lottery_sens=0.2, chase_high_sens=0.0, dip_buy_sens=1.0),
    # 短线反转/逆势型：涨了卖、跌了买（短周期逆势，不等同于日内 VWAP 短线客）
    PersonaSpec("retail_contrarian", activity=0.16, index_sens=-0.7, stock_sens=-0.6,
                sentiment_sens=-0.5, reversion_sens=-1.0, bias=0.0, size_mult=0.8,
                aggressive=0.22, aggr_ticks=1, passive_ticks=3,
                cancel_p=0.10, chase_p=0.25, max_orders=3,
                attention_sens=0.5, profit_take_pct=3.0, disposition_sens=1.0,
                loss_hold_sens=0.5, avg_down_sens=0.6, panic_sens=0.4,
                panic_pct=8.0, lottery_sens=0.1, vwap_sens=0.0, chase_high_sens=0.0, dip_buy_sens=0.7),
    # 价值型：低频、大单、偏逆向（相对慢速参考价低买高卖），不追涨
    PersonaSpec("value", activity=0.05, index_sens=-0.2, stock_sens=-0.5,
                sentiment_sens=-0.3, reversion_sens=-1.2, bias=0.05, size_mult=1.5,
                aggressive=0.18, aggr_ticks=1, passive_ticks=4,
                cancel_p=0.05, chase_p=0.05, max_orders=4,
                attention_sens=0.1, profit_take_pct=10.0, disposition_sens=0.4,
                loss_hold_sens=0.8, avg_down_sens=1.0, panic_sens=0.1,
                panic_pct=12.0, lottery_sens=0.0, vwap_sens=0.0, chase_high_sens=0.05, dip_buy_sens=0.8),
    # 纯噪声：不看任何信号
    PersonaSpec("noise", activity=0.20, index_sens=0.0, stock_sens=0.0,
                sentiment_sens=0.0, reversion_sens=0.0, bias=0.0, size_mult=0.5,
                aggressive=0.25, aggr_ticks=1, passive_ticks=2,
                cancel_p=0.04, chase_p=0.02, max_orders=2,
                attention_sens=0.1, profit_take_pct=5.0, disposition_sens=0.3,
                loss_hold_sens=0.3, avg_down_sens=0.1, panic_sens=0.3,
                panic_pct=10.0, lottery_sens=0.3, chase_high_sens=0.15, dip_buy_sens=0.15),
    # 日内短线投机客：围绕「当日成交量加权均价 VWAP」低买高卖，高频小单、快进快出。
    # 这是唯一一类把「当日均价」当参考价的画像——均价回归来自这类参与者的订单，不是全局规则。
    PersonaSpec("day_trader", activity=0.34, index_sens=0.1, stock_sens=0.3,
                sentiment_sens=0.2, reversion_sens=0.0, bias=0.0, size_mult=0.7,
                aggressive=0.35, aggr_ticks=2, passive_ticks=1,
                cancel_p=0.16, chase_p=0.45, max_orders=3,
                attention_sens=0.8, profit_take_pct=2.0, disposition_sens=0.6,
                loss_hold_sens=0.2, avg_down_sens=0.0, panic_sens=0.4,
                panic_pct=6.0, lottery_sens=0.5, vwap_sens=-1.8, chase_high_sens=0.1, dip_buy_sens=0.6),
    # 机构：低频、大单、相对理性（也会追动量，但不受处置效应/彩票偏好支配）
    PersonaSpec("institution", activity=0.05, index_sens=0.6, stock_sens=0.5,
                sentiment_sens=0.4, reversion_sens=0.2, bias=0.0, size_mult=2.0,
                aggressive=0.35, aggr_ticks=2, passive_ticks=2,
                cancel_p=0.18, chase_p=0.45, max_orders=6,
                attention_sens=0.1, profit_take_pct=15.0, disposition_sens=0.3,
                loss_hold_sens=0.5, avg_down_sens=0.2, panic_sens=0.2,
                panic_pct=8.0, lottery_sens=0.0, chase_high_sens=0.2, dip_buy_sens=0.5),
)


@dataclass
class MarketConfig:
    """一个模拟市场的全部可调参数。"""

    # ---------- 标的 ----------
    symbol: str = "600778"
    stock_name: str = "600778"

    # ---------- 游戏进度 ----------
    days: int = 30
    start_date: str = "2026-01-12"      # 历史数据最后一天(01-09，周五)之后的下一个交易日

    # ---------- 玩家 ----------
    master_cash: Decimal = field(default_factory=lambda: D("50000000"))
    master_stocks: int = 1_000_000          # 玩家初始 100 万股；其余流通股分散给 AI 账户

    # ---------- AI 账户与财富分布 ----------
    ai_accounts: int = 49_999
    ai_shares_total: int = 299_000_000    # 其余 2.99 亿股全部分散给 AI 账户
    lot_size: int = 100
    total_float_shares: int = 300_000_000
    # 持股：对数正态（单位=手），再按总股本缩放；比 Pareto 更接近「多数散户小仓位 + 少数大户」
    holdings_lognormal_mu: float = 2.3
    holdings_lognormal_sigma: float = 1.6
    # 现金：对数正态（单位=元）
    cash_lognormal_mu: float = 9.0
    cash_lognormal_sigma: float = 1.6
    cash_min: int = 1_000
    # 画像分配：按总资产从高到低，前 5% 为机构；其余按「风险偏好 1~5」分类，
    # 不同风险类型对应不同交易逻辑（见 risk_persona_mix）。
    institution_fraction: float = 0.05
    risk_persona_mix: Dict[int, Tuple[Tuple[str, float], ...]] = field(
        default_factory=lambda: {
            # 风险 1-2（保守）：低频、价值/处置型，少追涨
            1: (("value", 0.60), ("retail_disposition", 0.40)),
            2: (("value", 0.40), ("retail_disposition", 0.35), ("retail_bottom", 0.25)),
            # 风险 3（稳健）：部分跟风/处置/追涨/噪声
            3: (("retail_herd", 0.35), ("retail_disposition", 0.25),
                ("retail_momentum", 0.25), ("noise", 0.15)),
            # 风险 4（进取）：追涨 + 日内 VWAP 短线 + 彩票 + 抄底
            4: (("day_trader", 0.32), ("retail_momentum", 0.25),
                ("retail_lottery", 0.18), ("retail_contrarian", 0.25)),
            # 风险 5（激进）：日内短线 / 彩票 / 追涨
            5: (("day_trader", 0.38), ("retail_lottery", 0.28), ("retail_momentum", 0.34)),
        })
    # 财富分层（用于判富/风险偏好，以及给不同画像做参考）
    tier_thresholds: Tuple[Decimal, ...] = (
        D("5000000"), D("1000000"), D("200000"),
    )

    # ---------- 大盘指数 ----------
    index_base: float = 3200.0
    index_tick_pct: float = 0.0002       # 每个 tick 在 ±0.02% 内均匀变化
    index_trend_ticks: int = 80          # 指数趋势回看 80 tick（约 2 分钟模拟时间）
    index_display_digits: int = 2

    # ---------- 价格与规则 ----------
    open_price: Decimal = field(default_factory=lambda: D("7.05"))
    price_tick: Decimal = field(default_factory=lambda: D("0.01"))
    price_limit_pct: Decimal = field(default_factory=lambda: D("0.10"))
    enforce_price_limit: bool = True    # A 股 ±10% 涨跌停（防止订单流把价格打到 0）
    commission_rate: Decimal = field(default_factory=lambda: D("0"))
    stamp_duty_rate: Decimal = field(default_factory=lambda: D("0"))

    # ---------- 交易时间 ----------
    trade_minutes: float = 30.0          # 交易时段 09:30–10:00（半小时）
    ticks_per_day: int = 1200            # 每 tick 模拟 1.5 秒；一个交易日现实时长 30 分钟（1800 秒）
    day_real_seconds: float = 1800.0     # 现实时间 30 分钟/天（与 09:30–10:00 一一对应）
    chart_point_ticks: int = 10          # 分时图每 10 个 tick（15 秒）画一个固定点 + 一根固定量柱（120 个）
    ticks_per_frame: int = 1             # UI 每 1.5 秒推进 1 个 tick（不做批量加速）
    ui_timer_ms: int = 1500

    # ---------- AI 订单流 ----------
    accounts_per_tick: int = 188         # 1200 tick × 188 ≈ 22.6 万次采样/天（与旧版一致）
    size_pct_base: float = 0.008         # 单笔仓位 = base × 风险档 × 画像倍数
    size_pct_max: float = 0.06
    risk_weights: Tuple[float, ...] = (0.01, 0.05, 0.12, 0.35, 0.47)

    # 日内活跃度：开盘 5 分钟 / 收盘前 5 分钟明显活跃，其余时段很清淡；
    # 高活跃与清淡之间用平滑过渡（activity_ramp_minutes）逐渐变化；曲线按全天均值=1 归一。
    activity_open_boost: float = 2.2
    activity_close_boost: float = 2.2
    activity_mid: float = 0.20            # 中间时段的活跃度（相对高活跃时段）
    activity_open_minutes: float = 5.0    # 开盘活跃窗口（分钟）
    activity_close_minutes: float = 5.0   # 收盘前活跃窗口（分钟）
    activity_ramp_minutes: float = 4.0    # 高活跃 ↔ 清淡的平滑过渡时长（分钟）

    # 涨跌停时的 AI 行为
    limit_up_activity: float = 0.10       # 涨停时整体成交活跃度大幅降低（普通画像约剩 10%）
    limit_down_activity: float = 0.40     # 跌停时整体活跃度也降低（但抄底盘会额外参与）
    limit_chase_prob: float = 0.10        # 涨停时「看好后市」的追高概率上限 × chase_high_sens
    limit_dip_prob: float = 0.45          # 跌停时「抄底」概率上限 × dip_buy_sens

    # 所有画像共有的「价格偏离开盘价」回归强度（负=均值回归，抑制单边）
    # 价格只由订单流决定：不再有「相对参考价/昨收」的全局回归项。
    # AI 的参考价 EMA 只用于各画像自身的短线动量/反转判断（见 TradingModel._signals）。
    reference_ema_alpha: float = 0.0045     # 参考价 EMA 更新速度（约每 5~6 分钟模拟时间跟上新价位）
    # 日内短线投机客判断「相对当日 VWAP 偏离」的归一化尺度（0.8% 视为满分）
    vwap_dev_scale: float = 0.8

    # 每个 AI 都会评估自己的持仓盈亏：盈利越高越想卖、亏得越多越想买。
    # 各画像的 disposition_sens / avg_down_sens 在这两个基础强度上叠加。
    universal_profit_sell: float = 0.6    # 盈利卖出基础强度（相对 profit_take_pct 归一）
    universal_loss_buy: float = 0.5       # 亏损买入基础强度（亏 10% 记 1，最多 3 倍）

    # 挂单离现价过远时视为「过期报价」，AI 会优先撤掉/重挂，让订单簿跟随最新价格
    stale_order_pct: float = 0.012          # 离现价超过 1.2% 视为过期
    stale_manage_prob: float = 0.6          # 存在过期委托时额外触发管理的概率


    # 单笔委托不超过对手盘可见深度（前 5 档）的这个比例，避免一笔单扫穿整个盘口
    max_order_depth_ratio: float = 0.5

    # 开盘前的隔夜挂单（给订单簿一个初始深度，避免开盘第一笔单把价格打飞）
    seed_levels: int = 5               # 上下各挂几档
    seed_lots_per_level: int = 120     # 每档总手数
    seed_accounts_per_level: int = 30  # 每档由几个账户分摊

    # 未成交委托总量上限：超过后每 tick 撤掉最老的一批，避免挂单无限堆积
    max_open_orders: int = 15000
    stale_cancel_per_tick: int = 300

    # 情绪：由大盘 tick 收益、个股涨跌、消息共同驱动
    sentiment_decay: float = 0.987
    sentiment_index_weight: float = 8.0
    sentiment_stock_weight: float = 4.0

    # 突发消息（只影响 AI 情绪，不改指数本身）
    news_prob_per_tick: float = 0.0001875   # 约 0.225 条/天（1200 tick）
    news_strength: float = 0.9
    news_decay_ticks: int = 240            # 消息影响约 6 分钟模拟时间
    news_drift_per_tick: float = 0.0025    # 消息存在期间每 tick 给情绪加的方向性漂移

    # ---------- 画像 ----------
    personas: Dict[str, PersonaSpec] = field(
        default_factory=lambda: {p.name: p for p in DEFAULT_PERSONAS})
    persona_weights: Tuple[Tuple[str, float], ...] = (
        ("retail_trend", 0.35), ("retail_contrarian", 0.25), ("noise", 0.40))

    # ---------- 数据文件 ----------
    history_file: str = "original_data.pkl"
    # 存档：默认在项目根目录 saves/；MSIX 等只读安装目录通过 COWBOY_SAVE_DIR 指定用户可写目录
    save_file: str = field(default_factory=lambda: str(
        (Path(os.environ["COWBOY_SAVE_DIR"]) if os.environ.get("COWBOY_SAVE_DIR")
         else Path(__file__).resolve().parent.parent / "saves")
        / "cowboy_save.pkl"))

    # ---------- 随机种子 ----------
    seed: int = 20261214
