# -*- coding: utf-8 -*-
"""限价订单簿与撮合引擎（V2 重写）。

设计要点
--------
1. **价格由成交产生**：主动单（穿价限价单）吃掉对手盘，成交价即最新价；
   被动单挂在订单簿里排队。没有「外力改价」。
2. **价格-时间优先**：同一价格档内 FIFO，跨档按价格优先。
3. **不丢单**：主动单未成交的剩余部分一律挂回订单簿；撤单/收盘统一释放冻结。
4. **账户与引擎的单一接口**：下单冻结 / 成交 / 撤单三个动作由账户类实现，
   引擎只负责撮合并调用它们，保证「订单—成交—账户」闭环、守恒可验证。
5. **K 线单位与历史数据一致**：Volume 用「手」，涨跌幅/振幅/换手率用百分数(%)。

保留旧接口（`build_market`/`get_snapshot`/`get_intra_day_price`/`intraday_kline` 等），
使旧版 MainUI 在本阶段仍能启动；UI 将在下一阶段重写。
"""
from __future__ import annotations

import bisect
import time
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Deque, Dict, List, Optional, Tuple

import pandas as pd
from pandas import DataFrame

from config import MarketConfig, D


def q2(value) -> Decimal:
    """四舍五入到分（价格最小变动）。"""
    return D(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class Order:
    """一条限价委托。remaining 会随成交递减；挂单时 remaining 即簿内剩余量。"""

    order_id: str
    side: str            # 'BUY' / 'SELL'
    price: Decimal       # 限价
    quantity: int        # 原始委托股数
    user_id: str
    timestamp: float
    remaining: int = 0
    filled: int = 0

    def __post_init__(self):
        if self.remaining == 0:
            self.remaining = self.quantity


class StockMatchingEngine:
    """单标的限价订单簿撮合引擎。"""

    def __init__(self, config: Optional[MarketConfig] = None,
                 open_price=None, prev_close=None, symbol: str = ""):
        self.config = config or MarketConfig()
        self.symbol = symbol or self.config.symbol
        self.accounts: Dict[str, object] = {}

        # 价格档 -> FIFO 队列
        self.bids: Dict[Decimal, Deque[Order]] = {}
        self.asks: Dict[Decimal, Deque[Order]] = {}
        # 升序价格列表；买盘最优 = 最后一个，卖盘最优 = 第一个
        self.bid_prices: List[Decimal] = []
        self.ask_prices: List[Decimal] = []

        self.orders: Dict[str, Order] = {}
        self.next_order_id = 0
        # 每个用户当前挂在簿上的委托 id（AI 撤单/追价、账户对账用）
        self.user_orders: Dict[str, List[str]] = {}

        self.trades: List[Dict] = []

        self.open_price: Decimal = D(open_price if open_price is not None else self.config.open_price)
        self.prev_close: Decimal = D(prev_close if prev_close is not None else self.open_price)
        self.current_price: Decimal = self.open_price
        self.close_price: Decimal = self.prev_close
        self.high_price: Decimal = self.open_price
        self.low_price: Decimal = self.open_price
        self.vol: int = 0                     # 当日成交股数
        self.price_vol: Decimal = Decimal("0")  # 当日成交额（元）

        # 每日涨跌停（以昨收为基准，四舍五入到分）
        self.limit_pct: Decimal = self.config.price_limit_pct
        self.limit_up: Decimal = q2(self.prev_close * (Decimal("1") + self.limit_pct))
        self.limit_down: Decimal = q2(self.prev_close * (Decimal("1") - self.limit_pct))

        # 自适应参考价（EMA）：AI 的「锚」不再固定于开盘价，而是跟随最新成交价
        self.reference_price: float = float(self.prev_close)
        self.reference_alpha: float = self.config.reference_ema_alpha
        self.vwap: float = float(self.open_price)   # 当日成交量加权均价（VWAP）
        # 分时图按「每 chart_point_ticks 个 tick」聚合：1800 tick ÷ 10 = 180 个点/量柱
        self.chart_point_ticks: int = max(1, int(self.config.chart_point_ticks))
        self.bucket_count: int = max(
            1, (int(self.config.ticks_per_day) + self.chart_point_ticks - 1)
            // self.chart_point_ticks)
        self.bucket_volumes: List[int] = [0] * self.bucket_count
        self.bucket_amounts: List[float] = [0.0] * self.bucket_count
        self.bucket_closes: List[Optional[float]] = [None] * self.bucket_count
        self.tick_count: int = 0
        self.last_reject_reason: str = ""

        self.time_span: float = self.config.day_real_seconds / 60.0  # 供旧 UI 判断「一天结束」
        self.trade_minutes: float = self.config.trade_minutes
        self.sim_start: Optional[datetime] = None
        self.sim_end: Optional[datetime] = None
        self.sim_time: Optional[datetime] = None
        self.price_path: List[Dict] = []
        self.intraday_kline: Dict = {}

    # ------------------------------------------------------------------ 时钟
    def _ensure_clock(self) -> None:
        if self.sim_start is None:
            self.initialize_data()

    def initialize_data(self) -> None:
        """重置为「当日开盘」状态（不影响账户资产，只重置行情与时钟）。"""
        today = datetime.today()
        self.sim_start = datetime(today.year, today.month, today.day, 9, 30)
        self.sim_end = self.sim_start + timedelta(minutes=self.config.trade_minutes)
        self.sim_time = self.sim_start
        self.current_price = self.open_price
        self.high_price = self.open_price
        self.low_price = self.open_price
        self.vol = 0
        self.price_vol = Decimal("0")
        self.vwap = float(self.open_price)
        self.bucket_volumes = [0] * self.bucket_count
        self.bucket_amounts = [0.0] * self.bucket_count
        self.bucket_closes = [None] * self.bucket_count
        self.tick_count = 0
        self.price_path = [{"day": self.sim_start, "close": float(self.current_price)}]
        self._refresh_kline()

    def tick(self) -> None:
        """推进一个撮合 tick（模拟时钟前进）。"""
        self._ensure_clock()
        self.tick_count += 1
        step_seconds = self.config.trade_minutes * 60.0 / max(1, self.config.ticks_per_day)
        self.sim_time = min(self.sim_time + timedelta(seconds=step_seconds), self.sim_end)
        self.price_path.append({"day": self.sim_time, "close": float(self.current_price)})
        self._refresh_kline()

    # ------------------------------------------------------------------ 盘口
    def set_accounts(self, accounts: Dict[str, object]) -> None:
        self.accounts = accounts

    def best_bid_price(self) -> Optional[Decimal]:
        return self.bid_prices[-1] if self.bid_prices else None

    def best_ask_price(self) -> Optional[Decimal]:
        return self.ask_prices[0] if self.ask_prices else None

    def _add_level(self, side: str, price: Decimal) -> None:
        prices = self.bid_prices if side == "BUY" else self.ask_prices
        if price not in prices:
            bisect.insort(prices, price)

    def _remove_level(self, side: str, price: Decimal) -> None:
        prices = self.bid_prices if side == "BUY" else self.ask_prices
        idx = bisect.bisect_left(prices, price)
        if idx < len(prices) and prices[idx] == price:
            prices.pop(idx)

    def _book_of(self, side: str) -> Dict[Decimal, Deque[Order]]:
        return self.bids if side == "BUY" else self.asks

    # ------------------------------------------------------------------ 下单
    def submit_order(self, side: str, price, quantity: int,
                     user_id: str) -> Tuple[Optional[Order], List[Dict]]:
        """提交一条限价单，返回 (委托对象或 None, 本次产生的成交列表)。

        None 表示被拒绝（参数非法 / 账户资金或持仓不足）。
        """
        if side not in ("BUY", "SELL"):
            return None, []
        price = q2(price)
        if quantity <= 0 or price <= 0:
            return None, []
        if self.config.enforce_price_limit and (price > self.limit_up or price < self.limit_down):
            self.last_reject_reason = f"价格超出涨跌停（{self.limit_down} ~ {self.limit_up}）"
            return None, []
        self.last_reject_reason = ""

        account = self.accounts.get(user_id)
        if account is None:
            return None, []
        if not account.reserve_for_order(side, price, quantity):
            return None, []

        self.next_order_id += 1
        order = Order(order_id=f"{self.next_order_id:06d}", side=side, price=price,
                      quantity=quantity, user_id=user_id, timestamp=time.time())
        self.orders[order.order_id] = order

        trades = self._match(order)
        if order.remaining > 0:
            self._add_to_book(order)
            self._register_user_order(order)
        else:
            self.orders.pop(order.order_id, None)
        self.trades.extend(trades)
        return order, trades

    def add_limit_order(self, side: str, price, quantity: int, user_id: str) -> List[Dict]:
        """旧接口兼容：只返回成交列表。"""
        _, trades = self.submit_order(side, price, quantity, user_id)
        return trades

    def _add_to_book(self, order: Order) -> None:
        book = self._book_of(order.side)
        self._add_level(order.side, order.price)
        book.setdefault(order.price, deque()).append(order)

    # ---------------------------- 用户挂单索引（AI 撤单/追价使用）
    def _register_user_order(self, order: Order) -> None:
        self.user_orders.setdefault(order.user_id, []).append(order.order_id)

    def _unregister_user_order(self, user_id: str, order_id: str) -> None:
        ids = self.user_orders.get(user_id)
        if not ids:
            return
        try:
            ids.remove(order_id)
        except ValueError:
            pass
        if not ids:
            self.user_orders.pop(user_id, None)

    def open_orders_for(self, user_id: str) -> List[Order]:
        """返回某个用户当前挂在订单簿上的委托（按挂单时间）。"""
        ids = self.user_orders.get(user_id)
        if not ids:
            return []
        return [self.orders[oid] for oid in ids if oid in self.orders]

    def _match(self, order: Order) -> List[Dict]:
        trades: List[Dict] = []
        if order.side == "BUY":
            while order.remaining > 0 and self.ask_prices:
                best = self.ask_prices[0]
                if best > order.price:
                    break
                trades.extend(self._consume_level(order, best, self.asks[best]))
                if not self.asks.get(best):
                    self.asks.pop(best, None)
                    self._remove_level("SELL", best)
        else:
            while order.remaining > 0 and self.bid_prices:
                best = self.bid_prices[-1]
                if best < order.price:
                    break
                trades.extend(self._consume_level(order, best, self.bids[best]))
                if not self.bids.get(best):
                    self.bids.pop(best, None)
                    self._remove_level("BUY", best)
        return trades

    def _consume_level(self, aggressor: Order, price: Decimal,
                       level: Deque[Order]) -> List[Dict]:
        trades: List[Dict] = []
        while level and aggressor.remaining > 0:
            passive = level[0]
            qty = min(passive.remaining, aggressor.remaining)
            if qty <= 0:
                level.popleft()
                continue
            trades.append(self._fill(aggressor, passive, qty, price))
            aggressor.remaining -= qty
            aggressor.filled += qty
            passive.remaining -= qty
            passive.filled += qty
            if passive.remaining <= 0:
                level.popleft()
                self.orders.pop(passive.order_id, None)
                self._unregister_user_order(passive.user_id, passive.order_id)
        return trades

    def _fill(self, aggressor: Order, passive: Order, qty: int, price: Decimal) -> Dict:
        """成交：同一函数内更新买卖双方账户，保证对账一致。"""
        if aggressor.side == "BUY":
            buy_order, sell_order = aggressor, passive
        else:
            buy_order, sell_order = passive, aggressor

        buyer = self.accounts[buy_order.user_id]
        seller = self.accounts[sell_order.user_id]
        buyer.apply_fill("BUY", qty, price, buy_order.price)
        seller.apply_fill("SELL", qty, price, sell_order.price)

        trade = {
            "trade_id": f"{len(self.trades) + 1:06d}",
            "price": price,
            "qty": int(qty),
            "buy_id": buy_order.order_id,
            "sell_id": sell_order.order_id,
            "timestamp": time.time(),
            "aggressor_id": aggressor.order_id,
        }
        self._record_trade(price, qty)
        return trade

    def _record_trade(self, price: Decimal, qty: int) -> None:
        self.current_price = price
        if price > self.high_price:
            self.high_price = price
        if price < self.low_price:
            self.low_price = price
        self.vol += qty
        self.price_vol += price * qty
        self.vwap = float(self.price_vol / self.vol) if self.vol else float(self.open_price)
        # 分时折线/成交量按「每 chart_point_ticks 个 tick」聚合：每 10 个 tick 一个点 + 一根量柱
        if self.bucket_volumes:
            bucket = (max(1, self.tick_count) - 1) // self.chart_point_ticks
            bucket = max(0, min(bucket, self.bucket_count - 1))
            self.bucket_volumes[bucket] += qty
            if self.bucket_amounts:
                self.bucket_amounts[bucket] += float(price) * qty
            if self.bucket_closes:
                self.bucket_closes[bucket] = float(price)
        if self.reference_alpha > 0:
            self.reference_price += self.reference_alpha * (float(price) - self.reference_price)
        self._refresh_kline()

    def _refresh_kline(self) -> None:
        cfg = self.config
        open_p = float(self.open_price)
        cur_p = float(self.current_price)
        self.intraday_kline = {
            "Open": open_p,
            "Close": cur_p,
            "High": float(self.high_price),
            "Low": float(self.low_price),
            "Volume": self.vol / cfg.lot_size,                       # 手
            "成交额": float(self.price_vol),                          # 元
            "振幅": (float(self.high_price) - float(self.low_price)) / open_p * 100 if open_p else 0.0,
            "涨跌幅": (cur_p - open_p) / open_p * 100 if open_p else 0.0,      # %
            "涨跌额": cur_p - open_p,
            "换手率": self.vol / cfg.total_float_shares * 100,          # %
            "当前": cur_p,
        }

    # ------------------------------------------------------------------ 撤单 / 收盘
    def cancel_order(self, order_id: str) -> bool:
        order = self.orders.pop(order_id, None)
        if order is None:
            return False
        book = self._book_of(order.side)
        level = book.get(order.price)
        if level is not None:
            try:
                level.remove(order)
            except ValueError:
                pass
            if not level:
                book.pop(order.price, None)
                self._remove_level(order.side, order.price)
        account = self.accounts.get(order.user_id)
        if account is not None and order.remaining > 0:
            account.on_cancelled(order.side, order.price, order.remaining)
        self._unregister_user_order(order.user_id, order.order_id)
        order.remaining = 0
        return True

    def cancel_all(self) -> int:
        count = 0
        for order_id in list(self.orders.keys()):
            if self.cancel_order(order_id):
                count += 1
        return count

    def settlement(self) -> int:
        """收盘：撤掉全部委托并记录收盘价。账户日结由 Market 负责（顺序：先撤单、再日结）。"""
        count = self.cancel_all()
        self.close_price = self.current_price
        return count

    # ------------------------------------------------------------------ 行情输出
    def get_snapshot(self, depth: int = 5) -> DataFrame:
        """五档盘口快照（item/value 长表，兼容旧 UI）。"""
        item_array: List[str] = []
        value_array: List = []
        for i, price in enumerate(reversed(self.bid_prices[-depth:]), start=1):
            vol = sum(o.remaining for o in self.bids.get(price, ()))
            item_array.extend([f"buy_{i}", f"buy_{i}_vol"])
            value_array.extend([price, int(vol / self.config.lot_size)])
        for i, price in enumerate(self.ask_prices[:depth], start=1):
            vol = sum(o.remaining for o in self.asks.get(price, ()))
            item_array.extend([f"sell_{i}", f"sell_{i}_vol"])
            value_array.extend([price, int(vol / self.config.lot_size)])
        return DataFrame({"item": item_array, "value": value_array})

    def get_orderbook(self, depth: int = 5) -> Dict:
        top_bids = [(p, sum(o.remaining for o in self.bids[p]))
                    for p in reversed(self.bid_prices[-depth:])]
        top_asks = [(p, sum(o.remaining for o in self.asks[p]))
                    for p in self.ask_prices[:depth]]
        spread = (top_asks[0][0] - top_bids[0][0]) if (top_asks and top_bids) else Decimal("0")
        return {
            "symbol": self.symbol,
            "top_bids": top_bids,
            "top_asks": top_asks,
            "spread": spread,
            "best_bid": top_bids[0][0] if top_bids else Decimal("0"),
            "best_ask": top_asks[0][0] if top_asks else Decimal("0"),
            "total_trades": len(self.trades),
        }

    def get_intra_day_price(self) -> DataFrame:
        """日内分时序列：每个 tick 一个点（时间轴为模拟交易时间 9:30 起）。"""
        self._ensure_clock()
        if not self.price_path:
            self.price_path = [{"day": self.sim_time, "close": float(self.current_price)}]
        return DataFrame(self.price_path)

    def get_recent_trades(self, limit: int = 10) -> List[Dict]:
        return self.trades[-limit:]
