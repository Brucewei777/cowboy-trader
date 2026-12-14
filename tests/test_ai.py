# -*- coding: utf-8 -*-
"""AI 画像与订单流测试：活跃度曲线、方向敏感度、尺寸、报价、报价上限。"""
from decimal import Decimal

from DealMaker import StockMatchingEngine
from TradingAccount import TradingAccount
from TradingModel import MarketContext, TradingModel
from config import MarketConfig


def make_ctx(price="7.20", open_price="7.20", cash="1000000", stocks=10000,
             persona="noise", risk=3, **cfg_over):
    cfg = MarketConfig(seed=42, **cfg_over)
    engine = StockMatchingEngine(cfg, open_price=cfg.open_price)
    engine.open_price = Decimal(open_price)
    engine.current_price = Decimal(price)
    account = TradingAccount(Decimal(cash), stocks, risk_preference=risk)
    account.persona = persona
    engine.set_accounts({str(account.user_id): account})
    return cfg, engine, account


def make_context(**over) -> MarketContext:
    base = dict(progress=0.3, activity=1.0, index_level=3200.0,
                index_tick_return_pct=0.0, index_day_change_pct=0.0,
                index_trend_pct=0.0, stock_day_change_pct=0.0,
                stock_trend_pct=0.0, sentiment=0.0, news_text="")
    base.update(over)
    return MarketContext(**base)


def collect(model, account, engine, context, n=4000):
    specs = []
    for _ in range(n):
        spec = model.decide(account, engine, context)
        if spec:
            specs.append(spec)
    return specs


def test_activity_curve_is_u_shaped_and_normalized():
    model = TradingModel(MarketConfig(seed=1))
    assert model.activity_at(0.0) > model.activity_at(0.5)
    assert model.activity_at(1.0) > model.activity_at(0.5)
    mean = sum(model._activity_curve) / len(model._activity_curve)
    assert abs(mean - 1.0) < 0.02


def test_decide_specs_are_valid():
    cfg, engine, account = make_ctx()
    model = TradingModel(cfg)
    specs = collect(model, account, engine, make_context(activity=2.0))
    assert specs
    sides = set()
    for spec in specs:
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


def test_aggressive_quotes_cross_spread_passive_stay_behind():
    cfg, engine, account = make_ctx(persona="institution")
    other = TradingAccount(Decimal("1000000"), 10000)
    engine.set_accounts({**engine.accounts, str(other.user_id): other})
    engine.submit_order("SELL", Decimal("7.21"), 100, str(other.user_id))
    engine.submit_order("BUY", Decimal("7.19"), 100, str(other.user_id))
    model = TradingModel(cfg)
    specs = collect(model, account, engine, make_context(activity=2.0), n=1500)
    assert any(s["aggressive"] for s in specs)
    assert any(not s["aggressive"] for s in specs)
    for spec in specs:
        if spec["side"] == "BUY":
            if spec["aggressive"]:
                assert spec["price"] >= Decimal("7.21")
            else:
                assert spec["price"] < Decimal("7.21")
        else:
            if spec["aggressive"]:
                assert spec["price"] <= Decimal("7.19")
            else:
                assert spec["price"] > Decimal("7.19")


def test_trend_persona_follows_index():
    cfg, engine, account = make_ctx(persona="retail_trend")
    model = TradingModel(cfg)
    up = collect(model, account, engine,
                 make_context(index_day_change_pct=0.6, index_trend_pct=0.4), n=3000)
    down = collect(model, account, engine,
                   make_context(index_day_change_pct=-0.6, index_trend_pct=-0.4), n=3000)
    up_buy = sum(1 for s in up if s["side"] == "BUY")
    down_buy = sum(1 for s in down if s["side"] == "BUY")
    assert up_buy > len(up) * 0.7
    assert down_buy < len(down) * 0.3


def test_contrarian_persona_fades_index():
    cfg, engine, account = make_ctx(persona="retail_contrarian")
    model = TradingModel(cfg)
    up = collect(model, account, engine,
                 make_context(index_day_change_pct=0.6, index_trend_pct=0.4), n=3000)
    up_buy = sum(1 for s in up if s["side"] == "BUY")
    assert up_buy < len(up) * 0.35


def test_sentiment_biases_direction():
    cfg, engine, account = make_ctx(persona="retail_trend")
    model = TradingModel(cfg)
    positive = collect(model, account, engine, make_context(sentiment=1.0), n=3000)
    negative = collect(model, account, engine, make_context(sentiment=-1.0), n=3000)
    pos_buy = sum(1 for s in positive if s["side"] == "BUY") / len(positive)
    neg_buy = sum(1 for s in negative if s["side"] == "BUY") / len(negative)
    assert pos_buy > 0.65 and neg_buy < 0.35


def test_size_multiplier_differs_by_persona():
    cfg, engine, account = make_ctx(persona="institution", cash="2000000", stocks=20000)
    model = TradingModel(cfg)
    inst = [s["quantity"] for s in
            collect(model, account, engine, make_context(activity=2.0), n=1200)]
    account.persona = "noise"
    noise = [s["quantity"] for s in
             collect(model, account, engine, make_context(activity=2.0), n=1200)]
    assert sum(inst) / len(inst) > 1.5 * (sum(noise) / len(noise))


def test_quote_for_order_respects_remaining_and_cash():
    cfg, engine, account = make_ctx(persona="institution", cash="2000", stocks=0)
    model = TradingModel(cfg)
    spec = model.quote_for_order(account, engine, make_context(activity=2.0),
                                 "BUY", remaining=10000)
    if spec:  # 现金不足时允许返回 None
        assert spec["quantity"] % cfg.lot_size == 0
        assert spec["quantity"] <= 10000
        assert spec["price"] * spec["quantity"] <= account.cash
