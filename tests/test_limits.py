# -*- coding: utf-8 -*-
"""每日涨跌停与 AI 参考价测试。"""
from datetime import timedelta
from decimal import Decimal

from DealMaker import StockMatchingEngine
from Market import ShareMarket
from TradingAccount import TradingAccount
from config import MarketConfig


def make_engine(prev_close="7.05", open_price="7.05", pct="0.10", enforce=True):
    cfg = MarketConfig(open_price=Decimal(open_price), price_limit_pct=Decimal(pct),
                       enforce_price_limit=enforce)
    engine = StockMatchingEngine(cfg, open_price=Decimal(open_price),
                                 prev_close=Decimal(prev_close))
    buyer = TradingAccount(Decimal("1000000"), 0)
    seller = TradingAccount(Decimal("1000000"), 10000)
    engine.set_accounts({str(buyer.user_id): buyer, str(seller.user_id): seller})
    return cfg, engine, buyer, seller


def test_limit_prices_from_previous_close():
    _cfg, engine, _buyer, _seller = make_engine()
    assert engine.prev_close == Decimal("7.05")
    assert engine.close_price == Decimal("7.05")
    # 7.05 × 1.1 = 7.755 -> 四舍五入 7.76；7.05 × 0.9 = 6.345 -> 6.35
    assert engine.limit_up == Decimal("7.76")
    assert engine.limit_down == Decimal("6.35")


def test_orders_outside_limits_are_rejected():
    _cfg, engine, buyer, seller = make_engine()
    cash = buyer.cash
    order, trades = engine.submit_order("BUY", Decimal("7.80"), 100, str(buyer.user_id))
    assert order is None and trades == []
    assert buyer.cash == cash and buyer.freeze_cash == 0
    assert "涨跌停" in engine.last_reject_reason

    order, _ = engine.submit_order("SELL", Decimal("6.30"), 100, str(seller.user_id))
    assert order is None
    assert seller.freeze_stock == 0

    # 边界价可以下单
    order, _ = engine.submit_order("BUY", Decimal("7.76"), 100, str(buyer.user_id))
    assert order is not None
    order, _ = engine.submit_order("SELL", Decimal("6.35"), 100, str(seller.user_id))
    assert order is not None


def test_trade_price_stays_inside_limits():
    _cfg, engine, buyer, seller = make_engine()
    engine.submit_order("SELL", Decimal("7.76"), 100, str(seller.user_id))
    order, trades = engine.submit_order("BUY", Decimal("7.76"), 100, str(buyer.user_id))
    assert order is not None and trades
    assert engine.current_price == Decimal("7.76")
    assert engine.current_price <= engine.limit_up
    assert engine.high_price <= engine.limit_up


def test_reference_price_follows_trades():
    _cfg, engine, buyer, seller = make_engine(enforce=False)
    start = engine.reference_price
    for _ in range(30):
        engine.submit_order("SELL", Decimal("7.50"), 100, str(seller.user_id))
        engine.submit_order("BUY", Decimal("7.50"), 100, str(buyer.user_id))
    assert engine.reference_price > start
    assert engine.reference_price < 7.60
    assert engine.reference_price > 7.30


def test_daily_limits_reset_from_previous_close():
    cfg = MarketConfig(ai_accounts=200, days=5, accounts_per_tick=20,
                       ticks_per_day=10, seed=7)
    market = ShareMarket(cfg)
    market.build_market(Decimal("7.05"))
    assert market.engine.limit_up == Decimal("7.76")
    market.close_market()

    market.date_index = 1
    market.build_market(Decimal("7.50"))     # 第二天开盘 = 前一天收盘
    assert market.engine.prev_close == Decimal("7.50")
    assert market.engine.open_price == Decimal("7.50")
    assert market.engine.limit_up == Decimal("8.25")     # 7.50 × 1.1
    assert market.engine.limit_down == Decimal("6.75")   # 7.50 × 0.9


def test_intraday_session_is_half_hour_and_minute_volumes():
    """分时时段 09:30–10:00（30 分钟）；成交量按模拟分钟聚合。"""
    cfg = MarketConfig(open_price=Decimal("7.05"), trade_minutes=30)
    engine = StockMatchingEngine(cfg, open_price=Decimal("7.05"),
                                 prev_close=Decimal("7.05"))
    engine.initialize_data()
    assert engine.sim_start.strftime("%H:%M") == "09:30"
    assert engine.sim_end.strftime("%H:%M") == "10:00"
    assert engine.sim_end - engine.sim_start == timedelta(minutes=30)
    assert len(engine.minute_volumes) == 30

    buyer = TradingAccount(Decimal("1000000"), 0)
    seller = TradingAccount(Decimal("1000000"), 1000)
    engine.set_accounts({str(buyer.user_id): buyer, str(seller.user_id): seller})
    engine.submit_order("SELL", Decimal("7.05"), 100, str(seller.user_id))
    engine.submit_order("BUY", Decimal("7.05"), 100, str(buyer.user_id))
    assert engine.minute_volumes[0] == 100
    assert engine.minute_closes[0] == 7.05

    for _ in range(5):                # 5 × 12s = 60s → 09:31
        engine.tick()
    engine.submit_order("SELL", Decimal("7.06"), 200, str(seller.user_id))
    engine.submit_order("BUY", Decimal("7.06"), 200, str(buyer.user_id))
    assert engine.minute_volumes[1] == 200
    assert engine.minute_closes[1] == 7.06
    assert engine.minute_closes[2] is None      # 该分钟尚无成交
    assert sum(engine.minute_volumes) == 300
