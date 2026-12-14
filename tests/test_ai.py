# -*- coding: utf-8 -*-
"""AI 散户行为测试：活跃度、追涨、羊群、处置效应、恐慌、注意力、彩票偏好。"""
from decimal import Decimal

from DealMaker import StockMatchingEngine
from TradingAccount import TradingAccount
from TradingModel import MarketContext, TradingModel
from config import MarketConfig


def make_ctx(price="7.20", open_price="7.20", cash="1000000", stocks=10000,
             persona="noise", risk=3, **cfg_over):
    cfg = MarketConfig(seed=42, **cfg_over)
    engine = StockMatchingEngine(cfg, open_price=Decimal(open_price),
                                 prev_close=Decimal(open_price))
    engine.open_price = Decimal(open_price)
    engine.close_price = Decimal(open_price)
    engine.prev_close = Decimal(open_price)
    engine.reference_price = float(open_price)
    engine.vwap = float(open_price)
    engine.current_price = Decimal(price)
    account = TradingAccount(Decimal(cash), stocks, risk_preference=risk)
    account.persona = persona
    engine.set_accounts({str(account.user_id): account})
    return cfg, engine, account


def make_context(**over) -> MarketContext:
    base = dict(progress=0.3, activity=1.0, index_level=3200.0,
                index_tick_return_pct=0.0, index_day_change_pct=0.0,
                index_trend_pct=0.0, stock_day_change_pct=0.0,
                stock_trend_pct=0.0, sentiment=0.0, news_text="",
                attention=0.0, volatility=0.0)
    base.update(over)
    return MarketContext(**base)


def collect(model, account, engine, context, n=4000):
    specs = []
    for _ in range(n):
        spec = model.decide(account, engine, context)
        if spec:
            specs.append(spec)
    return specs


def sell_ratio(specs):
    if not specs:
        return 0.0
    return sum(1 for s in specs if s["side"] == "SELL") / len(specs)


def test_activity_curve_is_u_shaped_and_normalized():
    model = TradingModel(MarketConfig(seed=1))
    assert model.activity_at(0.0) > model.activity_at(0.5)
    assert model.activity_at(1.0) > model.activity_at(0.5)
    mean = sum(model._activity_curve) / len(model._activity_curve)
    assert abs(mean - 1.0) < 0.02


def test_decide_specs_are_valid():
    cfg, engine, account = make_ctx(persona="retail_momentum")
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


def test_momentum_persona_chases_stock_gain():
    cfg, engine, account = make_ctx(persona="retail_momentum")
    model = TradingModel(cfg)
    up = collect(model, account, engine,
                 make_context(stock_day_change_pct=3.0, stock_trend_pct=2.0), n=3000)
    down = collect(model, account, engine,
                   make_context(stock_day_change_pct=-3.0, stock_trend_pct=-2.0), n=3000)
    up_buy = 1 - sell_ratio(up)
    down_buy = 1 - sell_ratio(down)
    assert up_buy > 0.65 and down_buy < 0.35


def test_herd_persona_follows_index_and_sentiment():
    cfg, engine, account = make_ctx(persona="retail_herd")
    model = TradingModel(cfg)
    bull = collect(model, account, engine,
                   make_context(index_day_change_pct=0.5, index_trend_pct=0.2,
                                sentiment=0.8), n=3000)
    bear = collect(model, account, engine,
                   make_context(index_day_change_pct=-0.5, index_trend_pct=-0.2,
                                sentiment=-0.8), n=3000)
    assert (1 - sell_ratio(bull)) > 0.7
    assert sell_ratio(bear) > 0.7


def test_disposition_effect_sells_winners_holds_losers():
    cfg, engine, account = make_ctx(persona="retail_disposition")
    model = TradingModel(cfg)
    context = make_context()
    # 盈利 44%：成本 5.00，现价 7.20
    account.cost_basis = Decimal("5.00") * account.total_stocks
    gain = collect(model, account, engine, context, n=3000)
    # 亏损 28%：成本 10.00，现价 7.20
    account.cost_basis = Decimal("10.00") * account.total_stocks
    loss = collect(model, account, engine, context, n=3000)
    assert sell_ratio(gain) > sell_ratio(loss) + 0.15
    assert sell_ratio(loss) < 0.35


def test_panic_selling_on_loss_and_market_drop():
    cfg, engine, account = make_ctx(persona="retail_herd")
    model = TradingModel(cfg)
    account.cost_basis = Decimal("10.00") * account.total_stocks   # 亏 28%
    calm = collect(model, account, engine,
                   make_context(index_day_change_pct=0.2), n=3000)
    panic = collect(model, account, engine,
                    make_context(index_day_change_pct=-0.5,
                                 stock_day_change_pct=-1.0), n=3000)
    assert sell_ratio(panic) > sell_ratio(calm) + 0.1


def test_attention_increases_activity():
    cfg, engine, account = make_ctx(persona="retail_momentum")
    model = TradingModel(cfg)
    quiet = collect(model, account, engine,
                    make_context(attention=0.0), n=4000)
    hot = collect(model, account, engine,
                  make_context(attention=1.0), n=4000)
    assert len(hot) > len(quiet) * 1.15


def test_lottery_persona_more_aggressive_when_volatile():
    cfg, engine, account = make_ctx(persona="retail_lottery")
    model = TradingModel(cfg)
    calm = collect(model, account, engine,
                   make_context(volatility=0.0), n=4000)
    wild = collect(model, account, engine,
                   make_context(volatility=1.0), n=4000)

    def aggr_ratio(specs):
        return sum(1 for s in specs if s["aggressive"]) / max(1, len(specs))

    assert aggr_ratio(wild) > aggr_ratio(calm) + 0.05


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
    if spec:
        assert spec["quantity"] % cfg.lot_size == 0
        assert spec["quantity"] <= 10000
        assert spec["price"] * spec["quantity"] <= account.cash


def test_no_global_price_anchor():
    """纯订单流：没有任何画像之外的价格回归项（噪声画像不受参考价/均价偏离影响）。"""
    cfg, engine, account = make_ctx(persona="noise")
    model = TradingModel(cfg)
    signals = {"index": 0.0, "stock": 0.0, "sentiment": 0.0,
               "reversion": 1.0, "vwap": 1.0}
    assert model._score(cfg.personas["noise"], signals) == 0.0


def test_day_trader_trades_around_vwap():
    """日内短线客：价格高于 VWAP 卖、低于 VWAP 买。"""
    cfg, engine, account = make_ctx(price="7.26", persona="day_trader")
    account.cost_basis = Decimal("7.20") * account.total_stocks
    model = TradingModel(cfg)
    engine.vwap = 7.20
    above = collect(model, account, engine, make_context(), n=2000)
    engine.current_price = Decimal("7.14")
    below = collect(model, account, engine, make_context(), n=2000)
    assert sell_ratio(above) > 0.6
    assert (1 - sell_ratio(below)) > 0.6
