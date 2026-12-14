# -*- coding: utf-8 -*-
"""订单簿撮合测试：价格-时间优先、部分成交、多档穿价、撤单、盘口、成交记录。"""
from decimal import Decimal

import pytest

from DealMaker import StockMatchingEngine
from TradingAccount import TradingAccount
from config import MarketConfig


def make_engine(accounts=None, open_price="7.22"):
    cfg = MarketConfig(open_price=Decimal(open_price))
    engine = StockMatchingEngine(cfg, open_price=cfg.open_price)
    accounts = accounts or {}
    engine.set_accounts(accounts)
    return engine, accounts


def new_account(accounts, cash="1000000", stocks=10000):
    account = TradingAccount(Decimal(cash), stocks)
    accounts[str(account.user_id)] = account
    return account


def book_qty(engine, side):
    book = engine.bids if side == "BUY" else engine.asks
    return {str(p): sum(o.remaining for o in d) for p, d in book.items()}


def test_price_time_priority():
    engine, accounts = make_engine()
    s1, s2, s3 = new_account(accounts), new_account(accounts), new_account(accounts)
    b1 = new_account(accounts)

    # s3 价格更优(7.29)，s1/s2 同价(7.30) 按时间先后排队
    engine.submit_order("SELL", Decimal("7.30"), 100, str(s1.user_id))
    engine.submit_order("SELL", Decimal("7.30"), 100, str(s2.user_id))
    engine.submit_order("SELL", Decimal("7.29"), 100, str(s3.user_id))

    _order, trades = engine.submit_order("BUY", Decimal("7.31"), 150, str(b1.user_id))
    assert [t["qty"] for t in trades] == [100, 50]
    assert [t["price"] for t in trades] == [Decimal("7.29"), Decimal("7.30")]
    assert trades[0]["sell_id"] == "000003"   # s3
    assert trades[1]["sell_id"] == "000001"   # s1 先于 s2

    assert s3.tradable_stocks == 9900 and s3.freeze_stock == 0
    # s1 被部分成交 50 股，剩余 50 股继续挂在 7.30
    assert s1.tradable_stocks == 9900 and s1.freeze_stock == 50
    assert s2.tradable_stocks == 9900 and s2.freeze_stock == 100
    assert b1.untradable_stocks == 150 and b1.freeze_cash == 0


def test_partial_fill_remainder_rests():
    engine, accounts = make_engine()
    seller = new_account(accounts)
    buyer = new_account(accounts)
    engine.submit_order("SELL", Decimal("7.25"), 50, str(seller.user_id))
    order, trades = engine.submit_order("BUY", Decimal("7.30"), 100, str(buyer.user_id))
    assert sum(t["qty"] for t in trades) == 50
    assert order is not None and order.remaining == 50
    assert book_qty(engine, "BUY") == {"7.30": 50}
    assert buyer.freeze_cash == Decimal("7.30") * 50
    assert buyer.untradable_stocks == 50


def test_sweep_multiple_levels_no_drop():
    engine, accounts = make_engine()
    sellers = [new_account(accounts) for _ in range(3)]
    buyer = new_account(accounts)
    for seller, price in zip(sellers, ["7.10", "7.11", "7.12"]):
        engine.submit_order("SELL", Decimal(price), 30, str(seller.user_id))
    order, trades = engine.submit_order("BUY", Decimal("7.13"), 100, str(buyer.user_id))
    assert sum(t["qty"] for t in trades) == 90
    assert order.remaining == 10
    # 剩余 10 股必须挂在 7.13，而不是被丢弃
    assert book_qty(engine, "BUY") == {"7.13": 10}
    assert buyer.freeze_cash == Decimal("7.13") * 10


def test_cancel_releases_cash_and_stock():
    engine, accounts = make_engine()
    buyer = new_account(accounts)
    seller = new_account(accounts)
    cash_before = buyer.cash
    buy_order, _ = engine.submit_order("BUY", Decimal("7.00"), 100, str(buyer.user_id))
    assert buyer.freeze_cash == Decimal("700")
    assert engine.cancel_order(buy_order.order_id)
    assert buyer.cash == cash_before and buyer.freeze_cash == 0

    sell_order, _ = engine.submit_order("SELL", Decimal("7.50"), 100, str(seller.user_id))
    assert seller.freeze_stock == 100 and seller.tradable_stocks == 9900
    assert engine.cancel_order(sell_order.order_id)
    assert seller.tradable_stocks == 10000 and seller.freeze_stock == 0
    assert engine.orders == {}


def test_snapshot_sorted_desc_and_asc():
    engine, accounts = make_engine()
    for price in ["7.00", "7.04", "7.02", "7.01", "7.03"]:
        engine.submit_order("BUY", Decimal(price), 100, str(new_account(accounts).user_id))
    for price in ["7.12", "7.06", "7.10", "7.08"]:
        engine.submit_order("SELL", Decimal(price), 100, str(new_account(accounts).user_id))
    snap = engine.get_snapshot()
    values = dict(zip(snap["item"], snap["value"]))
    assert [values[f"buy_{i}"] for i in range(1, 6)] == [
        Decimal(p) for p in ["7.04", "7.03", "7.02", "7.01", "7.00"]]
    assert [values[f"sell_{i}"] for i in range(1, 5)] == [
        Decimal(p) for p in ["7.06", "7.08", "7.10", "7.12"]]


def test_trade_ids_unique():
    engine, accounts = make_engine()
    IDs = set()
    for _ in range(5):
        seller = new_account(accounts)
        buyer = new_account(accounts)
        engine.submit_order("SELL", Decimal("7.20"), 100, str(seller.user_id))
        _order, trades = engine.submit_order("BUY", Decimal("7.21"), 100, str(buyer.user_id))
        IDs.update(t["trade_id"] for t in trades)
    assert len(IDs) == 5


def test_reject_invalid_orders_without_state_change():
    engine, accounts = make_engine()
    poor = new_account(accounts, cash="100")
    assert engine.submit_order("BUY", Decimal("7.20"), 100, str(poor.user_id))[0] is None
    assert poor.cash == Decimal("100") and poor.freeze_cash == 0

    no_stock = new_account(accounts, cash="100000", stocks=0)
    assert engine.submit_order("SELL", Decimal("7.20"), 100, str(no_stock.user_id))[0] is None
    assert no_stock.tradable_stocks == 0

    assert engine.submit_order("BUY", Decimal("0"), 100, str(poor.user_id))[0] is None
    assert engine.submit_order("BUY", Decimal("7.20"), 0, str(poor.user_id))[0] is None
    assert engine.submit_order("HOLD", Decimal("7.20"), 100, str(poor.user_id))[0] is None
    assert engine.orders == {}


def test_aggressive_sell_sweeps_bids():
    engine, accounts = make_engine()
    buyers = [new_account(accounts) for _ in range(2)]
    seller = new_account(accounts)
    engine.submit_order("BUY", Decimal("7.20"), 40, str(buyers[0].user_id))
    engine.submit_order("BUY", Decimal("7.18"), 60, str(buyers[1].user_id))
    _order, trades = engine.submit_order("SELL", Decimal("7.17"), 50, str(seller.user_id))
    assert [t["qty"] for t in trades] == [40, 10]
    assert [t["price"] for t in trades] == [Decimal("7.20"), Decimal("7.18")]
    assert engine.current_price == Decimal("7.18")
    assert seller.cash == Decimal("1000000") + Decimal("40") * Decimal("7.20") + Decimal("10") * Decimal("7.18")
