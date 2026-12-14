# -*- coding: utf-8 -*-
"""AI 订单流模型测试：委托合法性、主动/被动报价、方向概率、价格限制。"""
import random
from decimal import Decimal

from DealMaker import StockMatchingEngine
from TradingAccount import TradingAccount
from TradingModel import TradingModel
from config import MarketConfig


def make_ctx(price="7.20", open_price="7.20", cash="1000000", stocks=10000, **cfg_kwargs):
    params = dict(open_price=Decimal(open_price), seed=42)
    params.update(cfg_kwargs)
    cfg = MarketConfig(**params)
    engine = StockMatchingEngine(cfg, open_price=cfg.open_price)
    engine.open_price = Decimal(open_price)
    engine.current_price = Decimal(price)
    account = TradingAccount(Decimal(cash), stocks)
    engine.set_accounts({str(account.user_id): account})
    return cfg, engine, account


def test_decide_returns_valid_specs():
    cfg, engine, account = make_ctx()
    model = TradingModel(cfg, random.Random(42))
    sides = set()
    for _ in range(500):
        spec = model.decide(account, engine)
        if spec is None:
            continue
        sides.add(spec["side"])
        assert spec["quantity"] > 0
        assert spec["quantity"] % cfg.lot_size == 0
        assert spec["price"] > 0
        assert spec["price"] == spec["price"].quantize(cfg.price_tick)
        if spec["side"] == "BUY":
            assert spec["price"] * spec["quantity"] <= account.cash
        else:
            assert spec["quantity"] <= account.tradable_stocks
    assert sides == {"BUY", "SELL"}


def test_aggressive_orders_cross_spread():
    cfg, engine, account = make_ctx(p_aggressive=1.0)
    other = TradingAccount(Decimal("1000000"), 10000)
    engine.set_accounts({**engine.accounts, str(other.user_id): other})
    engine.submit_order("SELL", Decimal("7.21"), 100, str(other.user_id))
    engine.submit_order("BUY", Decimal("7.19"), 100, str(other.user_id))
    model = TradingModel(cfg, random.Random(1))
    best_ask = engine.best_ask_price()
    best_bid = engine.best_bid_price()
    checked = 0
    for _ in range(300):
        spec = model.decide(account, engine)
        if spec is None:
            continue
        checked += 1
        if spec["side"] == "BUY":
            assert spec["price"] >= best_ask      # 穿价单：至少打到卖一
        else:
            assert spec["price"] <= best_bid      # 穿价单：至少打到买一
    assert checked > 100


def test_passive_orders_stay_behind_spread():
    cfg, engine, account = make_ctx(p_aggressive=0.0)
    other = TradingAccount(Decimal("1000000"), 10000)
    engine.set_accounts({**engine.accounts, str(other.user_id): other})
    engine.submit_order("SELL", Decimal("7.21"), 100, str(other.user_id))
    engine.submit_order("BUY", Decimal("7.19"), 100, str(other.user_id))
    model = TradingModel(cfg, random.Random(2))
    best_ask, best_bid = engine.best_ask_price(), engine.best_bid_price()
    checked = 0
    for _ in range(300):
        spec = model.decide(account, engine)
        if spec is None:
            continue
        checked += 1
        if spec["side"] == "BUY":
            assert spec["price"] < best_ask
        else:
            assert spec["price"] > best_bid
    assert checked > 50


def test_anchor_reversion_biases_direction():
    cfg, engine, account = make_ctx(price="7.60", open_price="7.20", cash="2000000", stocks=20000)
    model = TradingModel(cfg, random.Random(3))
    counts = {"BUY": 0, "SELL": 0}
    for _ in range(4000):
        spec = model.decide(account, engine)
        if spec:
            counts[spec["side"]] += 1
    assert counts["SELL"] > counts["BUY"] * 1.5     # 明显高于开盘价 -> 卖盘更积极

    cfg2, engine2, account2 = make_ctx(price="6.80", open_price="7.20", cash="2000000", stocks=20000)
    model2 = TradingModel(cfg2, random.Random(4))
    counts2 = {"BUY": 0, "SELL": 0}
    for _ in range(4000):
        spec = model2.decide(account2, engine2)
        if spec:
            counts2[spec["side"]] += 1
    assert counts2["BUY"] > counts2["SELL"] * 1.5


def test_price_limit_clamps_orders():
    cfg, engine, account = make_ctx(price="7.95", open_price="7.20",
                                    cash="2000000", stocks=20000,
                                    enforce_price_limit=True)
    model = TradingModel(cfg, random.Random(5))
    low = Decimal("7.20") * (Decimal("1") - cfg.price_limit_pct)
    high = Decimal("7.20") * (Decimal("1") + cfg.price_limit_pct)
    checked = 0
    for _ in range(300):
        spec = model.decide(account, engine)
        if spec is None:
            continue
        checked += 1
        assert low <= spec["price"] <= high
    assert checked > 50
