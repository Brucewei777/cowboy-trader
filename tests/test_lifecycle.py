# -*- coding: utf-8 -*-
"""订单生命周期测试：用户挂单索引、撤单释放、被动成交清理、守恒。"""
import random
from decimal import Decimal

from DealMaker import StockMatchingEngine
from TradingAccount import TradingAccount
from config import MarketConfig


def make_pair():
    cfg = MarketConfig(open_price=Decimal("7.20"))
    engine = StockMatchingEngine(cfg, open_price=cfg.open_price)
    buyer = TradingAccount(Decimal("1000000"), 10000)
    seller = TradingAccount(Decimal("1000000"), 10000)
    engine.set_accounts({str(buyer.user_id): buyer, str(seller.user_id): seller})
    return engine, buyer, seller


def test_register_and_cancel():
    engine, buyer, seller = make_pair()
    order, _ = engine.submit_order("BUY", Decimal("7.00"), 100, str(buyer.user_id))
    assert engine.user_orders[str(buyer.user_id)] == [order.order_id]
    assert len(engine.open_orders_for(str(buyer.user_id))) == 1
    engine.cancel_order(order.order_id)
    assert engine.open_orders_for(str(buyer.user_id)) == []
    assert buyer.freeze_cash == 0


def test_passive_fill_removes_user_order():
    engine, buyer, seller = make_pair()
    sell_order, _ = engine.submit_order("SELL", Decimal("7.30"), 100, str(seller.user_id))
    assert engine.open_orders_for(str(seller.user_id))[0].order_id == sell_order.order_id
    engine.submit_order("BUY", Decimal("7.30"), 100, str(buyer.user_id))
    assert engine.open_orders_for(str(seller.user_id)) == []
    assert seller.freeze_stock == 0


def test_multiple_open_orders_and_cancel_all():
    engine, buyer, seller = make_pair()
    for price in ("7.00", "6.90", "6.80"):
        engine.submit_order("BUY", Decimal(price), 100, str(buyer.user_id))
    assert len(engine.open_orders_for(str(buyer.user_id))) == 3
    assert engine.cancel_all() == 3
    assert engine.open_orders_for(str(buyer.user_id)) == []
    assert engine.user_orders == {}
    assert buyer.freeze_cash == 0
    assert buyer.cash == Decimal("1000000")


def test_cancel_conserves_and_no_negative():
    cfg = MarketConfig(open_price=Decimal("7.20"))
    engine = StockMatchingEngine(cfg, open_price=cfg.open_price)
    rng = random.Random(11)
    accounts = [TradingAccount(Decimal("200000"), rng.randint(0, 5000)) for _ in range(6)]
    engine.set_accounts({str(a.user_id): a for a in accounts})
    money0 = sum(a.cash + a.freeze_cash for a in accounts)
    stock0 = sum(a.total_stocks for a in accounts)

    for _ in range(400):
        account = rng.choice(accounts)
        side = rng.choice(["BUY", "SELL"])
        price = Decimal(str(round(7.20 + rng.randint(-5, 5) * 0.01, 2)))
        qty = rng.choice([100, 200, 300])
        order, _ = engine.submit_order(side, price, qty, str(account.user_id))
        if order is not None and rng.random() < 0.25:
            engine.cancel_order(order.order_id)

    engine.cancel_all()
    for account in accounts:
        account.settle_day()
        assert account.freeze_cash == 0 and account.freeze_stock == 0
        assert account.cash >= 0 and account.tradable_stocks >= 0
    assert sum(a.cash + a.freeze_cash for a in accounts) == money0
    assert sum(a.total_stocks for a in accounts) == stock0
    assert engine.user_orders == {}
