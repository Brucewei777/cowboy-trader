# -*- coding: utf-8 -*-
"""市场测试：账户生成、日推进、守恒、换日、存档。"""
from decimal import Decimal

import pytest

from Market import ShareMarket
from config import MarketConfig


def small_config(**overrides):
    params = dict(
        ai_accounts=400,
        days=5,
        start_date="2026-01-12",
        accounts_per_tick=40,
        ticks_per_day=100,
        seed=123,
        cash_unit=5000,
    )
    params.update(overrides)
    return MarketConfig(**params)


def test_account_generation_invariants():
    market = ShareMarket(small_config())
    market.build_market()
    cfg = market.config
    assert len(market.accounts) == cfg.ai_accounts + 1
    assert market.master_account is not None

    total_stocks = sum(a.total_stocks for a in market.accounts.values())
    assert total_stocks == cfg.master_stocks + cfg.ai_shares_total == cfg.total_float_shares
    ai_accounts = [market.accounts[k] for k in market.ai_accounts_keys]
    assert all(a.total_stocks >= cfg.lot_size for a in ai_accounts)   # 没有人 0 持股
    assert all(a.total_stocks % cfg.lot_size == 0 for a in ai_accounts)
    assert all(a.cash > 0 for a in ai_accounts)
    assert all(1 <= a.risk_preference <= 5 for a in ai_accounts)


def test_trading_day_conservation_and_price_moves():
    market = ShareMarket(small_config())
    market.build_market()
    money0 = sum(a.cash + a.freeze_cash for a in market.accounts.values())
    stock0 = sum(a.total_stocks for a in market.accounts.values())

    for _ in range(market.config.ticks_per_day):
        market.run_market()

    summary = market.summary()
    assert summary["negatives"] == {"cash": 0, "freeze_cash": 0, "tradable_stocks": 0,
                                    "untradable_stocks": 0, "freeze_stock": 0}
    assert summary["money"] == money0
    assert summary["stocks"] == stock0
    assert summary["trades"] > 0
    assert summary["vol"] > 0
    assert summary["current_price"] != summary["open_price"]     # 价格必须能动
    assert market.engine.high_price > market.engine.low_price

    market.close_market()
    for account in market.accounts.values():
        assert account.freeze_cash == 0
        assert account.freeze_stock == 0
        assert account.cash >= 0 and account.tradable_stocks >= 0 and account.untradable_stocks >= 0
    assert sum(a.cash + a.freeze_cash for a in market.accounts.values()) == money0
    assert sum(a.total_stocks for a in market.accounts.values()) == stock0
    assert market.last_close == market.engine.current_price


def test_second_day_reuses_accounts():
    market = ShareMarket(small_config())
    market.build_market()
    for _ in range(market.config.ticks_per_day):
        market.run_market()
    close1 = market.engine.current_price
    market.close_market()
    market.date_index = 1
    market.build_market(close1)
    assert market.engine.open_price == close1
    money1 = sum(a.cash + a.freeze_cash for a in market.accounts.values())
    stock1 = sum(a.total_stocks for a in market.accounts.values())
    for _ in range(market.config.ticks_per_day):
        market.run_market()
    assert sum(a.cash + a.freeze_cash for a in market.accounts.values()) == money1
    assert sum(a.total_stocks for a in market.accounts.values()) == stock1


def test_trading_dates_skip_weekends():
    market = ShareMarket(small_config(days=10))
    market.build_market()
    from datetime import datetime
    assert len(market.date_array) == 10
    for day in market.date_array:
        assert datetime.strptime(day, "%Y-%m-%d").weekday() < 5


def test_save_and_load():
    from pathlib import Path
    save_path = Path(__file__).resolve().parent / "_tmp_save.pkl"
    if save_path.exists():
        save_path.unlink()

    cfg = small_config()
    market = ShareMarket(cfg)
    market.build_market()
    for _ in range(10):
        market.run_market()
    market.close_market()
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

    save_path.unlink(missing_ok=True)
