# -*- coding: utf-8 -*-
"""账户账务测试：冻结、成交、撤单、日结、组合估值。"""
import random
from decimal import Decimal

import pytest

from DealMaker import StockMatchingEngine
from TradingAccount import TradingAccount
from config import MarketConfig


def make_pair(open_price="7.22", cash="1000000", stocks=10000):
    cfg = MarketConfig(open_price=Decimal(open_price))
    engine = StockMatchingEngine(cfg, open_price=cfg.open_price)
    buyer = TradingAccount(Decimal(cash), 0)
    seller = TradingAccount(Decimal(cash), stocks)
    engine.set_accounts({str(buyer.user_id): buyer, str(seller.user_id): seller})
    return engine, buyer, seller, cfg


def test_reserve_and_release():
    acc = TradingAccount(Decimal("10000"), 500)
    assert acc.reserve_for_order("BUY", Decimal("7.00"), 100)
    assert acc.cash == Decimal("9300") and acc.freeze_cash == Decimal("700")
    acc.on_cancelled("BUY", Decimal("7.00"), 100)
    assert acc.cash == Decimal("10000") and acc.freeze_cash == 0

    assert acc.reserve_for_order("SELL", Decimal("7.00"), 200)
    assert acc.tradable_stocks == 300 and acc.freeze_stock == 200
    acc.on_cancelled("SELL", Decimal("7.00"), 200)
    assert acc.tradable_stocks == 500 and acc.freeze_stock == 0


def test_buy_fill_refunds_price_difference():
    engine, buyer, seller, _cfg = make_pair()
    seller.tradable_stocks = 1000
    engine.submit_order("SELL", Decimal("7.05"), 100, str(seller.user_id))
    cash_before = buyer.cash
    engine.submit_order("BUY", Decimal("7.10"), 100, str(buyer.user_id))
    # 冻结 710，实际成交 705，退回 5
    assert buyer.cash == cash_before - Decimal("705")
    assert buyer.freeze_cash == 0
    assert buyer.untradable_stocks == 100
    assert buyer.tradable_stocks == 0


def test_sell_fill_credits_cash_once():
    engine, buyer, seller, _cfg = make_pair()
    cash_before = seller.cash
    engine.submit_order("SELL", Decimal("7.30"), 100, str(seller.user_id))
    engine.submit_order("BUY", Decimal("7.30"), 100, str(buyer.user_id))
    assert seller.cash == cash_before + Decimal("730")
    assert seller.tradable_stocks == 9900
    assert seller.freeze_stock == 0
    # 股票守恒：买方 +100、卖方 -100
    assert buyer.total_stocks + seller.total_stocks == 10000


def test_settle_day_t_plus_1():
    acc = TradingAccount(Decimal("100000"), 500)
    assert acc.reserve_for_order("BUY", Decimal("7.00"), 100)
    acc.apply_fill("BUY", 100, Decimal("7.00"), Decimal("7.00"))
    assert acc.tradable_stocks == 500 and acc.untradable_stocks == 100
    acc.settle_day()
    assert acc.tradable_stocks == 600 and acc.untradable_stocks == 0


def test_portfolio_value_includes_frozen_stocks():
    acc = TradingAccount(Decimal("10000"), 500)
    acc.reserve_for_order("SELL", Decimal("8.00"), 500)
    # cash 10000 + 冻结股票 500*8 = 14000（旧版漏算 freeze_stock）
    assert acc.get_portfolio_value(Decimal("8.00")) == Decimal("14000")


def test_insufficient_funds_or_stocks_rejected_without_change():
    engine, buyer, seller, _cfg = make_pair()
    poor = TradingAccount(Decimal("500"), 0)
    engine.set_accounts({**engine.accounts, str(poor.user_id): poor})
    assert not poor.reserve_for_order("BUY", Decimal("7.20"), 100)
    assert poor.cash == Decimal("500")
    assert not poor.reserve_for_order("SELL", Decimal("7.20"), 100)
    assert poor.tradable_stocks == 0


def test_random_walk_accounting_invariants():
    """随机下单/撤单序列后，账户恒等式与守恒依然成立。"""
    cfg = MarketConfig(open_price=Decimal("7.20"))
    engine = StockMatchingEngine(cfg, open_price=cfg.open_price)
    rng = random.Random(7)
    accounts = []
    for _ in range(6):
        acc = TradingAccount(Decimal("200000"), rng.randint(0, 5000))
        accounts.append(acc)
    engine.set_accounts({str(a.user_id): a for a in accounts})

    money0 = sum(a.cash + a.freeze_cash for a in accounts)
    stock0 = sum(a.total_stocks for a in accounts)

    for _ in range(300):
        acc = rng.choice(accounts)
        side = rng.choice(["BUY", "SELL"])
        price = Decimal(str(round(7.20 + rng.randint(-5, 5) * 0.01, 2)))
        qty = rng.choice([100, 200, 300])
        order, _ = engine.submit_order(side, price, qty, str(acc.user_id))
        if order is not None and rng.random() < 0.2:
            engine.cancel_order(order.order_id)

    # 订单簿与账户冻结一一对应
    for order in engine.orders.values():
        assert order.remaining > 0
    engine.cancel_all()
    for acc in accounts:
        acc.settle_day()
        assert acc.freeze_cash == 0 and acc.freeze_stock == 0
        assert acc.cash >= 0 and acc.tradable_stocks >= 0
        assert acc.untradable_stocks == 0

    money1 = sum(a.cash + a.freeze_cash for a in accounts)
    stock1 = sum(a.total_stocks for a in accounts)
    assert money1 == money0
    assert stock1 == stock0
    # 且全市场货币/股票只在账户间转移，不可能变多
    assert sum(a.get_portfolio_value(Decimal("7.20")) for a in accounts) >= 0


def test_cost_basis_and_unrealized_pnl():
    acc = TradingAccount(Decimal("100000"), 1000)
    assert acc.average_cost == 0
    acc.set_initial_cost(Decimal("7.00"))
    assert acc.cost_basis == Decimal("7000")
    assert acc.average_cost == Decimal("7.00")
    assert abs(acc.unrealized_pnl_pct(Decimal("7.70")) - 10.0) < 1e-9
    assert abs(acc.unrealized_pnl_pct(Decimal("6.30")) + 10.0) < 1e-9
    # 浮动盈亏金额 = 持仓市值 − 持仓成本（不是持仓市值本身）
    assert acc.unrealized_pnl(Decimal("7.70")) == Decimal("700")
    assert acc.unrealized_pnl(Decimal("7.00")) == Decimal("0")
    assert acc.unrealized_pnl(Decimal("6.30")) == Decimal("-700")
    assert acc.get_portfolio_value(Decimal("7.70")) == Decimal("107700")


def test_sell_realizes_pnl_and_reduces_cost_basis():
    engine, buyer, seller, _cfg = make_pair()
    seller.set_initial_cost(Decimal("7.00"))     # 10000 股，成本 7 元
    assert seller.cost_basis == Decimal("70000")
    engine.submit_order("SELL", Decimal("7.70"), 100, str(seller.user_id))
    engine.submit_order("BUY", Decimal("7.70"), 100, str(buyer.user_id))
    assert seller.realized_pnl == Decimal("70")          # 100 股 × 0.70
    assert seller.realized_pnl_day == Decimal("70")
    assert seller.cost_basis == Decimal("69300")         # 70000 - 100×7
    assert seller.total_stocks == 9900
    # 日结后当日已实现盈亏清零
    seller.settle_day()
    assert seller.realized_pnl_day == 0
    assert seller.realized_pnl == Decimal("70")


def test_buy_adds_to_cost_basis():
    engine, buyer, seller, _cfg = make_pair()
    engine.submit_order("SELL", Decimal("7.10"), 100, str(seller.user_id))
    engine.submit_order("BUY", Decimal("7.10"), 100, str(buyer.user_id))
    assert buyer.cost_basis == Decimal("710")
    assert buyer.average_cost == Decimal("7.10")

