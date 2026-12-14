# -*- coding: utf-8 -*-
"""AI 交易者模型（V3）：画像分化 + 大盘/情绪 + 订单生命周期。

每一类 AI（画像 PersonaSpec）有各自的行为参数：
- 动作频率、下单尺寸、主动/被动倾向；
- 对大盘涨跌、个股涨跌、市场情绪、开盘价偏离的敏感度（正=顺势，负=逆向）；
- 撤单/追价概率与最大挂单数。

价格仍然只由撮合成交产生——模型只决定「下什么单 / 撤什么单」，
大盘指数与情绪只影响 AI 的**下单行为**，不直接改价。
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from config import MarketConfig, PersonaSpec, D


def q2(value) -> Decimal:
    return D(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def clip(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


@dataclass
class MarketContext:
    """Market 每个 tick 传给 AI 的市场环境快照。"""

    progress: float = 0.0                  # 当日进度 0~1
    activity: float = 1.0                  # 日内活跃度倍数（U 型，均值≈1）
    index_level: float = 0.0
    index_tick_return_pct: float = 0.0     # 本 tick 大盘涨跌幅(%)
    index_day_change_pct: float = 0.0      # 大盘当日涨跌幅(%)
    index_trend_pct: float = 0.0           # 大盘最近 N tick 涨跌幅(%)
    stock_day_change_pct: float = 0.0      # 个股当日涨跌幅(%)
    stock_trend_pct: float = 0.0           # 个股最近 N tick 涨跌幅(%)
    sentiment: float = 0.0                 # 市场情绪 -1~1
    news_text: str = ""                    # 当前生效的消息（"利好"/"利空"/空）
    attention: float = 0.0                 # 市场关注度 0~1（大盘/个股大波动、消息）
    volatility: float = 0.0                # 个股日内波动（振幅/2%，0~1）


class TradingModel:
    """订单流 AI。"""

    CURVE_STEPS = 100

    def __init__(self, config: Optional[MarketConfig] = None, rng: Optional[random.Random] = None):
        self.config = config or MarketConfig()
        self.rng = rng or random.Random(self.config.seed)
        self._activity_curve = self._build_activity_curve()

    # ------------------------------------------------------------------ 日内活跃度
    @staticmethod
    def _smoothstep(t: float) -> float:
        """平滑过渡函数 3t²-2t³（t∈[0,1]，两端斜率为 0）。"""
        t = clip(t, 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    def _build_activity_curve(self):
        """开盘 5 分钟 / 收盘前 5 分钟高度活跃，其余时段很清淡，中间用平滑过渡（不是突变）；
        曲线按全天均值=1 归一。"""
        cfg = self.config
        total_minutes = max(float(cfg.trade_minutes), 1e-6)
        open_frac = min(0.5, max(0.0, cfg.activity_open_minutes / total_minutes))
        close_frac = min(0.5, max(0.0, cfg.activity_close_minutes / total_minutes))
        ramp_frac = min(0.5, max(1e-6, cfg.activity_ramp_minutes / total_minutes))
        # 两段过渡不能互相重叠
        ramp_frac = min(ramp_frac, max(0.0, 0.5 * (1.0 - max(open_frac, close_frac))))
        mid = cfg.activity_mid
        close_start = 1.0 - close_frac
        values = []
        for i in range(self.CURVE_STEPS + 1):
            x = i / self.CURVE_STEPS
            # 开盘权重：开盘窗口内=1，窗口后 ramp 内平滑降到 0
            open_w = 0.0
            if x <= open_frac:
                open_w = 1.0
            elif ramp_frac > 0 and x < open_frac + ramp_frac:
                open_w = 1.0 - self._smoothstep((x - open_frac) / ramp_frac)
            # 收盘权重：收盘前窗口=1，窗口前 ramp 内从 0 平滑升到 1
            close_w = 0.0
            if x >= close_start:
                close_w = 1.0
            elif ramp_frac > 0 and x > close_start - ramp_frac:
                close_w = self._smoothstep((x - (close_start - ramp_frac)) / ramp_frac)
            raw = (mid
                   + (cfg.activity_open_boost - mid) * open_w
                   + (cfg.activity_close_boost - mid) * close_w)
            values.append(raw)
        mean = sum(values) / len(values)
        return tuple(v / mean for v in values)

    def activity_at(self, progress: float) -> float:
        idx = int(clip(progress, 0.0, 1.0) * self.CURVE_STEPS)
        return self._activity_curve[min(idx, self.CURVE_STEPS)]

    # ------------------------------------------------------------------ 信号
    def _persona(self, account) -> PersonaSpec:
        name = getattr(account, "persona", "noise")
        return self.config.personas.get(name, self.config.personas["noise"])

    def _signals(self, account, engine, ctx: MarketContext):
        open_price = float(engine.open_price) if engine.open_price else 0.0
        price = float(engine.current_price)
        # 参考价用 EMA 跟随最新价；只作为各画像自身的短线动量/反转参考
        reference = float(getattr(engine, "reference_price", 0.0) or open_price)
        reversion = (price - reference) / reference * 100 if reference else 0.0
        # 当日成交量加权均价（VWAP）
        vwap = float(getattr(engine, "vwap", 0.0) or open_price)
        vwap_dev = (price - vwap) / vwap * 100 if vwap else 0.0
        return {
            # 大盘：当日涨跌为主、最近 N tick 动量为辅（0.06% / 0.04% 视为满分）
            "index": clip(0.6 * clip(ctx.index_day_change_pct / 0.06)
                          + 0.4 * clip(ctx.index_trend_pct / 0.04)),
            # 个股：当日 + 最近动量
            "stock": clip(0.5 * clip(ctx.stock_day_change_pct / 1.2)
                          + 0.5 * clip(ctx.stock_trend_pct / 0.8)),
            "sentiment": clip(ctx.sentiment),
            "reversion": clip(reversion / 1.5),
            # 相对当日 VWAP 的偏离（只有 day_trader 等短线画像使用）
            "vwap": clip(vwap_dev / self.config.vwap_dev_scale),
        }

    def _score(self, persona: PersonaSpec, signals) -> float:
        # 纯订单流：不再有全局的「参考价/昨收回归」项。
        # 价格方向只来自各画像自己的交易逻辑：追涨、跟风、处置效应、VWAP 短线等。
        return (persona.index_sens * signals["index"]
                + persona.stock_sens * signals["stock"]
                + persona.sentiment_sens * signals["sentiment"]
                + persona.reversion_sens * signals["reversion"]
                + persona.vwap_sens * signals["vwap"]
                + persona.bias)

    # ------------------------------------------------------------------ 报价
    def _limit_price(self, account, engine, persona: PersonaSpec,
                     side: str, aggressive: bool, ctx: MarketContext) -> Optional[Decimal]:
        cfg = self.config
        tick = cfg.price_tick
        price = engine.current_price
        best_ask = engine.best_ask_price()
        best_bid = engine.best_bid_price()
        if side == "BUY":
            if aggressive:
                if best_ask is not None:
                    limit = best_ask + tick * self.rng.randint(0, max(1, persona.aggr_ticks))
                else:
                    limit = price          # 无对手盘时不加价，避免把价格「凭空抬高」
            else:
                limit = price - tick * self.rng.randint(1, max(1, persona.passive_ticks))
                if best_ask is not None and limit >= best_ask:
                    limit = best_ask - tick
        else:
            if aggressive:
                if best_bid is not None:
                    limit = best_bid - tick * self.rng.randint(0, max(1, persona.aggr_ticks))
                else:
                    limit = price
            else:
                limit = price + tick * self.rng.randint(1, max(1, persona.passive_ticks))
                if best_bid is not None and limit <= best_bid:
                    limit = best_bid + tick
        limit = q2(limit)
        if limit <= 0:
            return None
        if cfg.enforce_price_limit:
            low = getattr(engine, "limit_down", None)
            high = getattr(engine, "limit_up", None)
            if high is not None and limit > high:
                limit = high
            elif low is not None and limit < low:
                limit = low
        return limit

    # ------------------------------------------------------------------ 数量
    def _size(self, account, engine, price: Decimal, side: str, persona: PersonaSpec,
              ctx: MarketContext, cap_quantity: int = 0) -> int:
        cfg = self.config
        lot = cfg.lot_size
        total_value = account.get_portfolio_value(price)
        size_pct = min(cfg.size_pct_base * account.risk_preference * persona.size_mult,
                       cfg.size_pct_max)
        notional = total_value * D(size_pct)

        # 流动性约束：单笔不超过对手盘前 5 档可见深度的比例，避免一笔单扫穿盘口
        depth = 0
        if side == "BUY":
            for level in engine.ask_prices[:5]:
                depth += sum(o.remaining for o in engine.asks.get(level, ()))
        else:
            for level in engine.bid_prices[-5:]:
                depth += sum(o.remaining for o in engine.bids.get(level, ()))
        if depth > 0:
            liquidity_cap = max(lot, int(depth * cfg.max_order_depth_ratio))
            cap_quantity = liquidity_cap if cap_quantity <= 0 else min(cap_quantity, liquidity_cap)
        if side == "BUY":
            budget = min(notional, account.cash)
            if cap_quantity > 0:
                budget = min(budget, price * cap_quantity)
            if budget <= 0:
                return 0
            lots = int(budget / (price * lot))
            if lots < 1:
                if account.cash < price * lot:
                    return 0
                lots = 1
            quantity = lots * lot
            if cap_quantity > 0:
                quantity = min(quantity, (cap_quantity // lot) * lot)
            return quantity if quantity >= lot else 0
        else:
            available = account.tradable_stocks
            if cap_quantity > 0:
                available = min(available, cap_quantity)
            lots = int(notional / (price * lot))
            if lots < 1:
                if available < lot:
                    return 0
                lots = 1
            lots = min(lots, available // lot)
            return lots * lot

    # ------------------------------------------------------------------ 决策
    def decide(self, account, engine, ctx: Optional[MarketContext] = None) -> Optional[dict]:
        persona = self._persona(account)
        ctx = ctx or MarketContext(activity=1.0)
        signals = self._signals(account, engine, ctx)
        # 散户行为：市场越受关注（大盘/个股大波动、有消息），交易越活跃
        attention = clip(ctx.attention, 0.0, 1.0)
        act_prob = clip(persona.activity * ctx.activity
                        * (1.0 + 0.5 * persona.attention_sens * attention), 0.0, 1.0)

        # ---- 涨跌停状态：涨停时交易 AI 大幅减少；看好后市者仍会追高；跌停时投机者抄底 ----
        cfg = self.config
        price_dec = engine.current_price
        limit_up = getattr(engine, "limit_up", None)
        limit_down = getattr(engine, "limit_down", None)
        at_limit_up = bool(cfg.enforce_price_limit and limit_up is not None
                           and price_dec >= limit_up)
        at_limit_down = bool(cfg.enforce_price_limit and limit_down is not None
                             and price_dec <= limit_down)
        if at_limit_up:
            # 「看好后市」：情绪 + 大盘 + 个股强度的综合；乐观时追高概率高，悲观时几乎不追
            outlook = clip(0.6 * signals["sentiment"] + 0.5 * signals["index"]
                           + 0.3 * signals["stock"], -1.0, 1.0)
            bullish = 0.5 + 0.5 * math.tanh(1.5 * outlook)
            chase_p = clip(persona.chase_high_sens * cfg.limit_chase_prob * bullish,
                           0.0, 0.9)
            if self.rng.random() < chase_p:
                limit = q2(limit_up)
                quantity = self._size(account, engine, limit, "BUY", persona, ctx)
                if quantity <= 0:
                    return None
                return {"side": "BUY", "price": limit, "quantity": quantity,
                        "aggressive": True, "limit_action": "chase_high"}
            if self.rng.random() > act_prob * cfg.limit_up_activity:
                return None
        elif at_limit_down:
            # 跌停：整体清淡，但抄底型画像会在跌停价买入（抄底/捡便宜）
            dip_p = clip(persona.dip_buy_sens * cfg.limit_dip_prob, 0.0, 0.9)
            if self.rng.random() < dip_p:
                # 抄底盘愿意比跌停价高 1~3 个 tick 挂买单，尝试把价格从跌停价抬起来
                bounce = limit_down + cfg.price_tick * self.rng.randint(1, 3)
                limit = q2(min(limit_up, bounce))
                quantity = self._size(account, engine, limit, "BUY", persona, ctx)
                if quantity <= 0:
                    return None
                return {"side": "BUY", "price": limit, "quantity": quantity,
                        "aggressive": True, "limit_action": "dip_buy"}
            if self.rng.random() > act_prob * cfg.limit_down_activity:
                return None
        else:
            if self.rng.random() > act_prob:
                return None

        score = self._score(persona, signals)

        # ---- 每个 AI 都评估自己的持仓盈亏：盈利越高越想卖，亏得越多越想买 ----
        # 各画像的 disposition_sens / avg_down_sens 在基础强度上叠加，因此不存在「完全不看盈亏」的 AI。
        pnl_pct = account.unrealized_pnl_pct(engine.current_price)
        if pnl_pct > 0:
            take = max(float(persona.profit_take_pct), 1.0)
            # 以 2×profit_take_pct 作为「满格」参考，浮盈越高因子越大（上限 4 倍，单调递增）
            profit_factor = clip(pnl_pct / (take * 2.0), 0.0, 4.0)
            sell_sens = persona.disposition_sens + cfg.universal_profit_sell
            score -= sell_sens * profit_factor              # 浮盈越多，抛售意愿越强（连续单调）
        elif pnl_pct < 0:
            loss = -pnl_pct
            loss_factor = clip(loss / 10.0, 0.0, 3.0)       # 亏 10% 记 1，亏得越多越买（上限 3）
            score += persona.loss_hold_sens * min(loss_factor, 1.0)   # 死扛不卖
            buy_sens = persona.avg_down_sens + cfg.universal_loss_buy
            score += buy_sens * loss_factor                  # 越跌越买（每个 AI 都有基础项）
            market_down = (ctx.index_day_change_pct < -0.05
                           or ctx.stock_day_change_pct < -0.5)
            if loss > persona.panic_pct and market_down:
                score -= persona.panic_sens                 # 亏损 + 市场下跌 -> 恐慌卖

        p_buy = 0.5 + 0.5 * math.tanh(1.5 * score)
        side = "BUY" if self.rng.random() < p_buy else "SELL"

        volatility = clip(ctx.volatility, 0.0, 1.0)
        p_aggr = clip(persona.aggressive
                      + persona.lottery_sens * volatility * 0.3
                      + 0.08 * abs(signals["stock"])
                      + 0.05 * abs(signals["sentiment"])
                      + 0.05 * abs(signals["index"]), 0.05, 0.95)
        aggressive = self.rng.random() < p_aggr
        limit = self._limit_price(account, engine, persona, side, aggressive, ctx)
        if limit is None:
            return None
        quantity = self._size(account, engine, limit, side, persona, ctx)
        if quantity <= 0:
            return None
        return {"side": side, "price": limit, "quantity": quantity, "aggressive": aggressive}

    def quote_for_order(self, account, engine, ctx: MarketContext,
                        side: str, remaining: int) -> Optional[dict]:
        """为「撤单追价」重新报价：按剩余数量重新挂一单。"""
        persona = self._persona(account)
        signals = self._signals(account, engine, ctx)
        p_aggr = clip(persona.aggressive + 0.25 + 0.10 * abs(signals["stock"]), 0.05, 0.95)
        aggressive = self.rng.random() < p_aggr
        limit = self._limit_price(account, engine, persona, side, aggressive, ctx)
        if limit is None:
            return None
        quantity = self._size(account, engine, limit, side, persona, ctx, cap_quantity=remaining)
        if quantity <= 0:
            return None
        return {"side": side, "price": limit, "quantity": quantity, "aggressive": aggressive}
