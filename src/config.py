# -*- coding: utf-8 -*-
"""集中配置：市场、账户、AI 行为画像、大盘指数、交易时间等所有可调参数。

升级原则：所有「魔法数字」只允许出现在本文件；其他模块必须从 MarketConfig 读取。
"""
from __future__ import annotations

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


DEFAULT_PERSONAS = (
    # 追涨杀跌：追近期强势、对消息和情绪敏感、赚一点就跑、亏了也跑（怕继续跌）
    PersonaSpec("retail_momentum", activity=0.22, index_sens=0.5, stock_sens=1.1,
                sentiment_sens=0.6, reversion_sens=0.6, bias=0.05, size_mult=0.8,
                aggressive=0.40, aggr_ticks=2, passive_ticks=2,
                cancel_p=0.08, chase_p=0.30, max_orders=3,
                attention_sens=0.6, profit_take_pct=3.0, disposition_sens=1.2,
                loss_hold_sens=0.3, avg_down_sens=0.0, panic_sens=0.4,
                panic_pct=5.0, lottery_sens=0.3),
    # 处置效应：赚一点就卖、亏了死扛（卖盈持亏），交易频率中等
    PersonaSpec("retail_disposition", activity=0.18, index_sens=0.2, stock_sens=0.3,
                sentiment_sens=0.3, reversion_sens=-0.2, bias=0.0, size_mult=0.8,
                aggressive=0.30, aggr_ticks=1, passive_ticks=2,
                cancel_p=0.10, chase_p=0.20, max_orders=3,
                attention_sens=0.3, profit_take_pct=2.0, disposition_sens=2.0,
                loss_hold_sens=1.5, avg_down_sens=0.2, panic_sens=0.3,
                panic_pct=8.0, lottery_sens=0.1),
    # 彩票型/赌博型：偏好高波动、追大涨、频繁小额、亏了也敢扛
    PersonaSpec("retail_lottery", activity=0.20, index_sens=0.2, stock_sens=0.8,
                sentiment_sens=0.5, reversion_sens=0.4, bias=0.10, size_mult=0.6,
                aggressive=0.55, aggr_ticks=2, passive_ticks=2,
                cancel_p=0.12, chase_p=0.35, max_orders=3,
                attention_sens=0.8, profit_take_pct=8.0, disposition_sens=0.5,
                loss_hold_sens=0.9, avg_down_sens=0.3, panic_sens=0.8,
                panic_pct=10.0, lottery_sens=1.0),
    # 羊群/消息型：跟着大盘和情绪走，牛市追买、跌时恐慌卖
    PersonaSpec("retail_herd", activity=0.18, index_sens=0.8, stock_sens=0.4,
                sentiment_sens=0.8, reversion_sens=0.2, bias=0.0, size_mult=0.8,
                aggressive=0.35, aggr_ticks=2, passive_ticks=2,
                cancel_p=0.08, chase_p=0.25, max_orders=3,
                attention_sens=0.6, profit_take_pct=3.0, disposition_sens=0.8,
                loss_hold_sens=0.2, avg_down_sens=0.0, panic_sens=1.2,
                panic_pct=4.0, lottery_sens=0.2),
    # 抄底型：越跌越买、摊薄成本，反弹到成本附近就卖（也是处置效应）
    PersonaSpec("retail_bottom", activity=0.10, index_sens=-0.3, stock_sens=-0.7,
                sentiment_sens=-0.3, reversion_sens=-1.2, bias=0.05, size_mult=1.0,
                aggressive=0.22, aggr_ticks=1, passive_ticks=3,
                cancel_p=0.06, chase_p=0.10, max_orders=4,
                attention_sens=0.2, profit_take_pct=5.0, disposition_sens=1.0,
                loss_hold_sens=0.8, avg_down_sens=1.5, panic_sens=0.2,
                panic_pct=12.0, lottery_sens=0.2),
    # 纯噪声：不看任何信号
    PersonaSpec("noise", activity=0.20, index_sens=0.0, stock_sens=0.0,
                sentiment_sens=0.0, reversion_sens=0.0, bias=0.0, size_mult=0.5,
                aggressive=0.35, aggr_ticks=1, passive_ticks=2,
                cancel_p=0.04, chase_p=0.02, max_orders=2,
                attention_sens=0.1, profit_take_pct=5.0, disposition_sens=0.3,
                loss_hold_sens=0.3, avg_down_sens=0.1, panic_sens=0.3,
                panic_pct=10.0, lottery_sens=0.3),
    # 机构：低频、大单、相对理性（也会追动量，但不受处置效应/彩票偏好支配）
    PersonaSpec("institution", activity=0.05, index_sens=0.6, stock_sens=0.5,
                sentiment_sens=0.4, reversion_sens=0.2, bias=0.0, size_mult=2.0,
                aggressive=0.45, aggr_ticks=2, passive_ticks=2,
                cancel_p=0.18, chase_p=0.45, max_orders=6,
                attention_sens=0.1, profit_take_pct=15.0, disposition_sens=0.3,
                loss_hold_sens=0.5, avg_down_sens=0.2, panic_sens=0.2,
                panic_pct=8.0, lottery_sens=0.0),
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
    master_stocks: int = 100_000_000

    # ---------- AI 账户与财富分布 ----------
    ai_accounts: int = 49_999
    ai_shares_total: int = 200_000_000   # AI 持有 2 亿股
    lot_size: int = 100
    total_float_shares: int = 300_000_000
    # 持股：对数正态（单位=手），再按总股本缩放；比 Pareto 更接近「多数散户小仓位 + 少数大户」
    holdings_lognormal_mu: float = 2.3
    holdings_lognormal_sigma: float = 1.6
    # 现金：对数正态（单位=元）
    cash_lognormal_mu: float = 9.0
    cash_lognormal_sigma: float = 1.6
    cash_min: int = 1_000
    # 画像分配：按总资产从高到低，前 5% 为机构；其余按散户行为画像权重抽
    # （权重参考：追涨杀跌/处置效应/彩票偏好/羊群消息/抄底摊薄/噪声）
    institution_fraction: float = 0.05
    retail_mix: Tuple[Tuple[str, float], ...] = (
        ("retail_momentum", 0.30),
        ("retail_disposition", 0.22),
        ("retail_lottery", 0.13),
        ("retail_herd", 0.16),
        ("retail_bottom", 0.10),
        ("noise", 0.09),
    )
    # 财富分层（用于判富/风险偏好，以及给不同画像做参考）
    tier_thresholds: Tuple[Decimal, ...] = (
        D("5000000"), D("1000000"), D("200000"),
    )

    # ---------- 大盘指数 ----------
    index_base: float = 3200.0
    index_tick_pct: float = 0.0002       # 每个 tick 在 ±0.02% 内均匀变化
    index_trend_ticks: int = 10
    index_display_digits: int = 2

    # ---------- 价格与规则 ----------
    open_price: Decimal = field(default_factory=lambda: D("7.05"))
    price_tick: Decimal = field(default_factory=lambda: D("0.01"))
    price_limit_pct: Decimal = field(default_factory=lambda: D("0.10"))
    enforce_price_limit: bool = True    # A 股 ±10% 涨跌停（防止订单流把价格打到 0）
    commission_rate: Decimal = field(default_factory=lambda: D("0"))
    stamp_duty_rate: Decimal = field(default_factory=lambda: D("0"))

    # ---------- 交易时间 ----------
    trade_minutes: float = 60.0
    ticks_per_day: int = 150
    day_real_seconds: float = 120.0

    # ---------- AI 订单流 ----------
    accounts_per_tick: int = 1500
    size_pct_base: float = 0.008         # 单笔仓位 = base × 风险档 × 画像倍数
    size_pct_max: float = 0.06
    risk_weights: Tuple[float, ...] = (0.01, 0.05, 0.12, 0.35, 0.47)

    # 日内活跃度 U 型曲线（开盘/收盘更活跃）
    activity_open_boost: float = 0.9
    activity_close_boost: float = 0.9
    activity_tau: float = 0.12           # 曲线衰减时间常数（占全天比例）

    # 所有画像共有的「价格偏离开盘价」回归强度（负=均值回归，抑制单边）
    # 所有画像共有的「价格偏离参考价」回归强度（负=均值回归）。参考价用 EMA 跟随最新价，
    # 所以玩家把价格推高并站稳后，AI 的报价与方向会逐步围绕新的价格，而不是死守开盘价。
    common_reversion_sens: float = -2.0
    reference_ema_alpha: float = 0.035      # 参考价 EMA 更新速度（约 20~25 个 tick 跟上新价位）
    # 相对「昨收」的日级锚定：偏离越大越反向，避免开盘就一路打到涨跌停
    daily_anchor_sens: float = -1.5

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
    sentiment_decay: float = 0.90
    sentiment_index_weight: float = 8.0
    sentiment_stock_weight: float = 4.0

    # 突发消息（只影响 AI 情绪，不改指数本身）
    news_prob_per_tick: float = 0.0015   # 约 0.2 条/天
    news_strength: float = 0.9
    news_decay_ticks: int = 30

    # ---------- 画像 ----------
    personas: Dict[str, PersonaSpec] = field(
        default_factory=lambda: {p.name: p for p in DEFAULT_PERSONAS})
    persona_weights: Tuple[Tuple[str, float], ...] = (
        ("retail_trend", 0.35), ("retail_contrarian", 0.25), ("noise", 0.40))

    # ---------- 数据文件 ----------
    history_file: str = "original_data.pkl"
    # 存档放在项目根目录的 saves/ 下（src 目录在某些机器上没有新建文件权限）
    save_file: str = field(default_factory=lambda: str(
        Path(__file__).resolve().parent.parent / "saves" / "cowboy_save.pkl"))

    # ---------- 随机种子 ----------
    seed: int = 20261214
