# -*- coding: utf-8 -*-
"""AI 订单流模型（V2 重写）。

每个 tick 由 Market 采样若干账户，调用 `decide()` 得到一条委托：
- **主动单**：穿价限价单（买价 ≥ 卖一 / 卖价 ≤ 买一），成交后推动最新价；
- **被动单**：挂在现价下方（买）或上方（卖）排队。

方向由「财富分层基础概率 + 当日趋势 + 开盘价锚定」共同决定；
数量由账户风险档位决定，限制在组合价值的一小部分，避免旧版「单笔吃掉 20%~100% 现金」的问题。
价格只由撮合成交决定——模型只负责产生订单，不直接改价。
"""
from __future__ import annotations

import random
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from config import MarketConfig, D


def q2(value) -> Decimal:
    return D(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class TradingModel:
    """订单流 AI。"""

    def __init__(self, config: Optional[MarketConfig] = None, rng: Optional[random.Random] = None):
        self.config = config or MarketConfig()
        self.rng = rng or random.Random(self.config.seed)

    # ------------------------------------------------------------------ 方向
    def _tier(self, total_value: Decimal) -> int:
        for i, threshold in enumerate(self.config.tier_thresholds):
            if total_value >= threshold:
                return i
        return len(self.config.tier_thresholds)

    def _direction_probs(self, tier: int, price: Decimal, anchor: Decimal):
        buy, hold, sell = self.config.intent_up[tier]
        deviation = 0.0
        if anchor and anchor > 0:
            deviation = float((price - anchor) / anchor)
        if deviation < 0:
            buy, hold, sell = sell, hold, buy
        # 价格偏离开盘价过多时，反向交易概率提高（行为层面的均值回归）
        revert_pct = self.config.anchor_revert_pct
        if revert_pct > 0 and abs(deviation) > revert_pct:
            strength = min(1.0, abs(deviation) / revert_pct - 1.0) * self.config.anchor_revert_strength
            if deviation > 0:
                sell += strength
            else:
                buy += strength
        total = buy + hold + sell
        if total <= 0:
            return 0.0, 1.0, 0.0
        return buy / total, hold / total, sell / total

    # ------------------------------------------------------------------ 决策
    def decide(self, account, engine) -> Optional[dict]:
        """返回 {'side','price','quantity'} 或 None（观望/不满足条件）。"""
        cfg = self.config
        price = engine.current_price
        if price is None or price <= 0:
            return None
        anchor = engine.open_price if engine.open_price else price
        total_value = account.get_portfolio_value(price)
        tier = self._tier(total_value)
        p_buy, _p_hold, p_sell = self._direction_probs(tier, price, anchor)

        roll = self.rng.random()
        if roll < p_buy:
            side = "BUY"
        elif roll < p_buy + p_sell:
            side = "SELL"
        else:
            return None

        aggressive = self.rng.random() < cfg.p_aggressive
        tick = cfg.price_tick
        best_bid = engine.best_bid_price()
        best_ask = engine.best_ask_price()

        if side == "BUY":
            if aggressive:
                base = best_ask if best_ask is not None else price
                limit = base + tick * self.rng.randint(0, cfg.aggressive_ticks)
            else:
                limit = price - tick * self.rng.randint(1, cfg.passive_ticks)
                if best_ask is not None and limit >= best_ask:
                    limit = best_ask - tick
        else:
            if aggressive:
                base = best_bid if best_bid is not None else price
                limit = base - tick * self.rng.randint(0, cfg.aggressive_ticks)
            else:
                limit = price + tick * self.rng.randint(1, cfg.passive_ticks)
                if best_bid is not None and limit <= best_bid:
                    limit = best_bid + tick

        limit = q2(limit)
        if limit <= 0:
            return None

        if cfg.enforce_price_limit and anchor > 0:
            low = q2(anchor * (Decimal("1") - cfg.price_limit_pct))
            high = q2(anchor * (Decimal("1") + cfg.price_limit_pct))
            if limit > high:
                limit = high
            elif limit < low:
                limit = low

        size_pct = min(cfg.size_pct_base * account.risk_preference, cfg.size_pct_max)
        lot = cfg.lot_size
        notional = total_value * D(size_pct)   # 买卖都用「组合价值×比例」，保证双向流量平衡

        if side == "BUY":
            budget = min(notional, account.cash)
            if budget <= 0:
                return None
            lots = int(budget / (limit * lot))
            if lots < 1:
                if account.cash < limit * lot:
                    return None
                lots = 1
        else:
            lots = int(notional / (price * lot))
            if lots < 1:
                if account.tradable_stocks < lot:
                    return None
                lots = 1
            lots = min(lots, account.tradable_stocks // lot)
            if lots < 1:
                return None

        quantity = lots * lot
        if quantity <= 0:
            return None
        return {"side": side, "price": limit, "quantity": quantity}
