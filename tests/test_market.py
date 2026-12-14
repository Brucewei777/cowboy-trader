# -*- coding: utf-8 -*-
"""市场测试：账户/画像分布、大盘指数、日推进守恒、订单生命周期、存档。"""
from decimal import Decimal

from Market import ShareMarket
from config import MarketConfig


def small_config(**overrides):
    params = dict(
        ai_accounts=1200,
        days=5,
        start_date="2026-01-12",
        accounts_per_tick=200,
        ticks_per_day=120,
        seed=123,
    )
    params.update(overrides)
    return MarketConfig(**params)


def money_and_stocks(market):
    money = sum((a.cash + a.freeze_cash for a in market.accounts.values()), Decimal("0"))
    stocks = sum(a.total_stocks for a in market.accounts.values())
    return money, stocks


def test_account_generation_invariants():
    cfg = small_config()
    market = ShareMarket(cfg)
    market.build_market()
    assert len(market.accounts) == cfg.ai_accounts + 1
    assert market.master_account is not None

    total_stocks = sum(a.total_stocks for a in market.accounts.values())
    assert total_stocks == cfg.master_stocks + cfg.ai_shares_total == cfg.total_float_shares
    assert cfg.master_stocks == 1_000_000
    assert cfg.ai_shares_total == cfg.total_float_shares - cfg.master_stocks

    ai_accounts = [market.accounts[k] for k in market.ai_accounts_keys]
    assert all(a.total_stocks >= cfg.lot_size for a in ai_accounts)          # 没有 0 持股
    assert all(a.total_stocks % cfg.lot_size == 0 for a in ai_accounts)
    assert all(a.cash > 0 for a in ai_accounts)
    assert all(1 <= a.risk_preference <= 5 for a in ai_accounts)
    assert all(a.persona in cfg.personas for a in ai_accounts)

    personas = {}
    for account in ai_accounts:
        personas[account.persona] = personas.get(account.persona, 0) + 1
    # 机构按财富分配，数量符合配置比例（允许 ±1 取整）
    assert abs(personas.get("institution", 0) - round(cfg.ai_accounts * cfg.institution_fraction)) <= 1
    risk_names = {name for mix in cfg.risk_persona_mix.values() for name, _w in mix}
    assert set(personas) <= risk_names | {"institution"}
    assert sum(personas.values()) == cfg.ai_accounts
    # 风险分类决定交易逻辑：低风险不做追涨/彩票/日内短线，高风险不做价值型
    for account in ai_accounts:
        if account.persona == "institution":
            continue
        mix_names = {name for name, _w in cfg.risk_persona_mix.get(account.risk_preference, ())}
        assert account.persona in mix_names


def test_index_moves_every_tick_within_bounds():
    cfg = small_config()
    market = ShareMarket(cfg)
    market.build_market()
    level0 = market.index.level
    path0 = len(market.index.path)
    for _ in range(20):
        market.run_market()
    path = [p["close"] for p in market.index.path]
    assert len(path) == path0 + 20
    for prev, cur in zip(path, path[1:]):
        ret = (cur - prev) / prev
        assert -cfg.index_tick_pct - 1e-12 <= ret <= cfg.index_tick_pct + 1e-12
    assert market.index.level != level0
    assert market.index.high >= market.index.level >= market.index.low


def test_trading_day_conservation_and_price_moves():
    cfg = small_config()
    market = ShareMarket(cfg)
    market.build_market()
    money0, stock0 = money_and_stocks(market)

    for _ in range(cfg.ticks_per_day):
        market.run_market()

    summary = market.summary()
    assert summary["negatives"] == {"cash": 0, "freeze_cash": 0, "tradable_stocks": 0,
                                    "untradable_stocks": 0, "freeze_stock": 0}
    assert summary["money"] == money0
    assert summary["stocks"] == stock0
    assert summary["trades"] > 0
    assert summary["vol"] > 0
    assert summary["current_price"] != summary["open_price"]      # 价格必须能动
    assert market.engine.high_price > market.engine.low_price
    assert summary["behavior"]["orders"] > 0
    assert summary["personas"]
    assert market.persona_actions

    market.close_market()
    assert market.engine.user_orders == {}
    for account in market.accounts.values():
        assert account.freeze_cash == 0
        assert account.freeze_stock == 0
        assert account.cash >= 0 and account.tradable_stocks >= 0 and account.untradable_stocks >= 0
    assert sum(a.cash + a.freeze_cash for a in market.accounts.values()) == money0
    assert sum(a.total_stocks for a in market.accounts.values()) == stock0
    assert market.last_close == market.engine.current_price


def test_second_day_reuses_accounts_and_index():
    cfg = small_config()
    market = ShareMarket(cfg)
    market.build_market()
    for _ in range(cfg.ticks_per_day):
        market.run_market()
    close1 = market.engine.current_price
    index_close1 = market.index.level
    market.close_market()
    market.date_index = 1
    market.build_market(close1)
    assert market.engine.open_price == close1
    assert market.index.open == index_close1
    money1, stock1 = money_and_stocks(market)
    for _ in range(cfg.ticks_per_day):
        market.run_market()
    assert sum(a.cash + a.freeze_cash for a in market.accounts.values()) == money1
    assert sum(a.total_stocks for a in market.accounts.values()) == stock1


def test_trading_dates_skip_weekends():
    from datetime import datetime
    market = ShareMarket(small_config(days=10))
    market.build_market()
    assert len(market.date_array) == 10
    for day in market.date_array:
        assert datetime.strptime(day, "%Y-%m-%d").weekday() < 5


def test_news_event_updates_sentiment():
    market = ShareMarket(small_config(news_prob_per_tick=1.0))
    market.build_market()
    market.run_market()
    assert market.news is not None
    assert market.news_log
    assert market.sentiment != 0


def test_save_and_load():
    from pathlib import Path

    save_path = Path(__file__).resolve().parent / "_tmp_save.pkl"
    save_path.unlink(missing_ok=True)

    cfg = small_config()
    market = ShareMarket(cfg)
    market.build_market()
    for _ in range(30):
        market.run_market()
    market.close_market()
    index_level = market.index.level
    market.save(str(save_path))
    assert save_path.exists()

    cfg2 = small_config()
    cfg2.save_file = str(save_path)
    restored = ShareMarket(cfg2)
    restored.date_index = 0
    restored.build_market()
    assert len(restored.accounts) == len(market.accounts)
    assert restored.master_account is not None
    assert len(restored.ai_accounts_keys) == len(market.ai_accounts_keys)
    assert abs(restored.index.level - index_level) < 1e-9

    save_path.unlink(missing_ok=True)
