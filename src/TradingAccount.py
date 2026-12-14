# -*- coding: utf-8 -*-
"""交易账户（V2 重写）。

账务模型（单一事实源）
----------------------
- `cash`              可用资金
- `freeze_cash`       未成交买单占用资金
- `tradable_stocks`   可卖股票（T+1 已解禁）
- `untradable_stocks` 当日买入、次日才可卖
- `freeze_stock`      未成交卖单占用的股票（已从 tradable 扣除）

所有资金/持仓变动只发生在 5 个动作：下单冻结、成交、撤单、日结、统计。
引擎在撮合时调用 `apply_fill`，下单/撤单时调用 `reserve_for_order` / `on_cancelled`，
因此「订单簿状态」与「账户状态」由同一组事件驱动，可被守恒测试覆盖。
"""
from __future__ import annotations

import datetime
import random
import uuid
from decimal import Decimal

from config import D


class TradingAccount:
    """一个交易账户。资金用 Decimal，股数用 int（A 股整手）。"""

    __slots__ = (
        "user_id", "cash", "freeze_cash", "tradable_stocks", "untradable_stocks",
        "freeze_stock", "risk_preference", "history", "initial_capital", "record_history",
        "persona", "cost_basis", "realized_pnl", "realized_pnl_day",
    )

    def __init__(self, initial_cash=Decimal("100000"), initial_stocks: int = 0,
                 risk_preference: int = 1):
        self.user_id = uuid.uuid4()
        self.cash = D(initial_cash)
        self.freeze_cash = Decimal("0")
        self.tradable_stocks = int(initial_stocks)
        self.untradable_stocks = 0
        self.freeze_stock = 0
        self.risk_preference = int(risk_preference)
        self.history = []
        self.record_history = False
        self.initial_capital = self.cash  # 初始资金；持仓成本不便单独追踪，先记录现金
        self.persona = "noise"            # AI 行为画像（Market 生成时分配）
        # 持仓成本（用于处置效应/浮盈浮亏行为）：成本总额，卖出时按均价结转
        self.cost_basis = Decimal("0")
        self.realized_pnl = Decimal("0")
        self.realized_pnl_day = Decimal("0")

    # ------------------------------------------------------------------ 统计
    @property
    def total_stocks(self) -> int:
        return self.tradable_stocks + self.untradable_stocks + self.freeze_stock

    @property
    def stocks(self) -> int:
        """旧接口兼容：账户持有的股票总数。"""
        return self.total_stocks

    def get_portfolio_value(self, current_price) -> Decimal:
        price = D(current_price)
        return self.cash + self.freeze_cash + price * self.total_stocks

    def cal_risk_prefer(self, current_price) -> int:
        """财富越高越保守（沿用旧版的分层直觉）。"""
        items = [1, 2, 3, 4, 5]
        weights = [0.01, 0.05, 0.12, 0.35, 0.47]
        total_value = self.get_portfolio_value(current_price)
        if total_value > 1000000:
            self.risk_preference = random.choices(items, [0.8, 0.2, 0, 0, 0], k=1)[0]
        elif total_value > 500000:
            self.risk_preference = random.choices(items, [0.6, 0.3, 0.1, 0, 0], k=1)[0]
        else:
            self.risk_preference = random.choices(items, weights, k=1)[0]
        return self.risk_preference

    # ------------------------------------------------------------------ 账务事件
    def reserve_for_order(self, side: str, price, quantity: int) -> bool:
        """下单冻结；资金/持仓不足返回 False（订单不会进入订单簿）。"""
        quantity = int(quantity)
        price = D(price)
        if quantity <= 0 or price <= 0:
            return False
        if side == "BUY":
            need = price * quantity
            if self.cash < need:
                return False
            self.cash -= need
            self.freeze_cash += need
            return True
        if side == "SELL":
            if self.tradable_stocks < quantity:
                return False
            self.tradable_stocks -= quantity
            self.freeze_stock += quantity
            return True
        return False

    def apply_fill(self, side: str, qty: int, fill_price, limit_price) -> None:
        """成交（买方、卖方都走这里）。

        买单：按限价释放冻结，成交价与限价的差额退回现金，股票计入「当日不可卖」。
        卖单：释放冻结股票，现金按成交价入账，并按均价结转持仓成本、记录已实现盈亏。
        """
        qty = int(qty)
        fill_price = D(fill_price)
        limit_price = D(limit_price)
        if qty <= 0:
            return
        if side == "BUY":
            reserved = limit_price * qty
            self.freeze_cash -= reserved
            self.cash += reserved - fill_price * qty
            self.untradable_stocks += qty
            self.cost_basis += fill_price * qty
        elif side == "SELL":
            total_before = self.total_stocks
            avg_cost = (self.cost_basis / total_before) if total_before > 0 else Decimal("0")
            cost_out = avg_cost * qty
            self.freeze_stock -= qty
            self.cash += fill_price * qty
            self.cost_basis = max(Decimal("0"), self.cost_basis - cost_out)
            realized = fill_price * qty - cost_out
            self.realized_pnl += realized
            self.realized_pnl_day += realized

    def on_cancelled(self, side: str, price, qty: int) -> None:
        """撤单：释放冻结资金或股票。"""
        qty = int(qty)
        price = D(price)
        if qty <= 0:
            return
        if side == "BUY":
            amount = price * qty
            self.freeze_cash -= amount
            self.cash += amount
        elif side == "SELL":
            self.freeze_stock -= qty
            self.tradable_stocks += qty

    def settle_day(self) -> None:
        """日结：撤单完成后调用；当日买入的股票转为次日可卖。"""
        self.tradable_stocks += self.untradable_stocks
        self.untradable_stocks = 0
        self.realized_pnl_day = Decimal("0")

    # ---- 持仓成本 / 浮盈浮亏（散户行为决策用） ----
    @property
    def average_cost(self) -> Decimal:
        total = self.total_stocks
        return self.cost_basis / total if total > 0 else Decimal("0")

    def unrealized_pnl_pct(self, current_price) -> float:
        """当前持仓相对均价的浮动盈亏百分比（无持仓或成本为 0 返回 0）。"""
        price = D(current_price)
        avg = self.average_cost
        if avg <= 0:
            return 0.0
        return float((price - avg) / avg * 100)

    def unrealized_pnl(self, current_price) -> Decimal:
        """持仓浮动盈亏金额 = 持仓市值 − 持仓成本（按持仓均价计算；无持仓/无成本返回 0）。"""
        avg = self.average_cost
        if avg <= 0 or self.total_stocks <= 0:
            return Decimal("0")
        return (D(current_price) - avg) * self.total_stocks

    def set_initial_cost(self, price) -> None:
        """给初始持仓补上成本价（用于让新账户有浮盈浮亏可比）。"""
        self.cost_basis = D(price) * self.total_stocks

    # 旧接口兼容：旧版 Market.close_market 里叫 settle_accounts
    def settle_accounts(self) -> None:
        self.settle_day()

    # ------------------------------------------------------------------ 玩家下单接口（旧 UI 使用）
    def _record_history(self, side: str, symbol: str, quantity: int, price, amount) -> None:
        if not self.record_history:
            return
        self.history.append({
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": side,
            "symbol": symbol,
            "quantity": int(quantity),
            "price": str(price),
            "amount": str(amount),
        })

    def buy(self, symbol: str, lots: int, price, trading_engine) -> bool:
        """按「手」买入限价单；返回是否被接受（资金不足为 False）。"""
        lot_size = getattr(getattr(trading_engine, "config", None), "lot_size", 100)
        quantity = int(lots) * lot_size
        order, _trades = trading_engine.submit_order("BUY", price, quantity, str(self.user_id))
        if order is None:
            return False
        self._record_history("BUY", symbol, order.quantity, order.price, order.price * order.quantity)
        return True

    def sell(self, symbol: str, lots: int, price, trading_engine) -> bool:
        lot_size = getattr(getattr(trading_engine, "config", None), "lot_size", 100)
        quantity = int(lots) * lot_size
        order, _trades = trading_engine.submit_order("SELL", price, quantity, str(self.user_id))
        if order is None:
            return False
        self._record_history("SELL", symbol, order.quantity, order.price, order.price * order.quantity)
        return True

    def __repr__(self) -> str:  # 调试友好
        return (f"TradingAccount(id={str(self.user_id)[:8]}, cash={self.cash}, "
                f"freeze_cash={self.freeze_cash}, tradable={self.tradable_stocks}, "
                f"untradable={self.untradable_stocks}, freeze_stock={self.freeze_stock}, "
                f"risk={self.risk_preference})")
