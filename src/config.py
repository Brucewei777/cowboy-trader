# -*- coding: utf-8 -*-
"""集中配置：市场、账户、AI 订单流、交易时间等所有可调参数。

升级原则：所有「魔法数字」只允许出现在本文件；其他模块必须从 MarketConfig 读取。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Tuple


def D(value) -> Decimal:
    """把 int/float/str/Decimal 统一转成 Decimal（经 str，避免 float 二进制误差）。"""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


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

    # ---------- AI 账户与股本 ----------
    ai_accounts: int = 49_999            # 加上玩家共 5 万账户
    ai_shares_total: int = 200_000_000   # AI 持有 2 亿股
    pareto_alpha: float = 2.5            # 持股幂律指数
    # 现金分布：档位 × 单位；原版每档是 unit*level（1500 档 = 1.5 千万）
    cash_unit: int = 1_500
    cash_levels: Tuple[int, ...] = (1500, 750, 300, 75, 30, 5)
    cash_probs: Tuple[float, ...] = (0.0013, 0.0021, 0.0237, 0.0316, 0.1684, 0.7734)
    cash_jitter: float = 0.33            # 现金在档位上的正态扰动比例
    lot_size: int = 100                  # 一手 = 100 股
    total_float_shares: int = 300_000_000  # 流通股本（AI 2 亿 + 玩家 1 亿），用于换手率

    # ---------- 价格与规则 ----------
    open_price: Decimal = field(default_factory=lambda: D("7.05"))
    price_tick: Decimal = field(default_factory=lambda: D("0.01"))
    price_limit_pct: Decimal = field(default_factory=lambda: D("0.10"))
    enforce_price_limit: bool = False    # 先按用户要求不做涨跌停，留开关
    commission_rate: Decimal = field(default_factory=lambda: D("0"))
    stamp_duty_rate: Decimal = field(default_factory=lambda: D("0"))

    # ---------- 交易时间 ----------
    trade_minutes: float = 60.0          # 模拟一天 = 60 个「交易分钟」
    ticks_per_day: int = 150             # 一天内撮合 tick 数（与 UI 刷新频率配合）
    day_real_seconds: float = 120.0      # 现实中一天持续 120 秒（旧 UI 的节奏）

    # ---------- AI 订单流 ----------
    accounts_per_tick: int = 1500         # 每 tick 采样多少个账户下单
    p_aggressive: float = 0.5            # 下单时选择主动单（穿价）的概率
    aggressive_ticks: int = 2            # 主动单最多穿几档
    passive_ticks: int = 3               # 被动单离现价几档
    size_pct_base: float = 0.006         # 单笔委托占现金/持仓比例 = base * 风险档位
    size_pct_max: float = 0.03
    risk_weights: Tuple[float, ...] = (0.01, 0.05, 0.12, 0.35, 0.47)

    # 财富分层意图（按总资产分 4 档）：(买, 观望, 卖)
    intent_up: Tuple[Tuple[float, float, float], ...] = (
        (0.12, 0.76, 0.12),   # >= 1000 万
        (0.16, 0.68, 0.16),   # >= 500 万
        (0.20, 0.62, 0.18),   # >= 100 万
        (0.22, 0.56, 0.22),   # < 100 万
    )
    tier_thresholds: Tuple[Decimal, ...] = (
        D("10000000"), D("5000000"), D("1000000"),
    )
    anchor_revert_pct: float = 0.015     # 价格偏离开盘价的比例阈值
    anchor_revert_strength: float = 1.5  # 偏离时反向概率增强系数
    seed: int = 20261214

    # ---------- 数据文件 ----------
    history_file: str = "original_data.pkl"
    save_file: str = "cowboy_save.pkl"
