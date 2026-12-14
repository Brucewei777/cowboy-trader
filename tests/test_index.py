# -*- coding: utf-8 -*-
"""大盘指数测试：每 tick 变化幅度、日线统计、确定性。"""
from MarketIndex import MarketIndex
from config import MarketConfig


def make_index(seed: int = 42) -> MarketIndex:
    cfg = MarketConfig(seed=seed, index_base=3200.0, index_tick_pct=0.0002)
    return MarketIndex(cfg)


def test_tick_return_within_bounds():
    idx = make_index()
    idx.start_day()
    for _ in range(2000):
        ret = idx.tick()
        assert -0.0002 - 1e-12 <= ret <= 0.0002 + 1e-12
    assert len(idx.path) == 2001


def test_day_bar_consistency():
    idx = make_index()
    idx.start_day()
    open_level = idx.level
    for _ in range(100):
        idx.tick()
    assert idx.open == open_level
    assert idx.prev_close == open_level
    assert abs(idx.day_change - (idx.level - idx.open)) < 1e-9
    assert abs(idx.day_change_pct - (idx.level - idx.open) / idx.open * 100) < 1e-9
    assert idx.high >= idx.level >= idx.low
    assert idx.high >= idx.open >= idx.low


def test_trend_pct_matches_last_n_ticks():
    idx = make_index()
    idx.start_day()
    for _ in range(30):
        idx.tick()
    n = 10
    start = idx.path[-1 - n]["close"]
    expected = (idx.level - start) / start * 100
    assert abs(idx.trend_pct(n) - expected) < 1e-9


def test_deterministic_with_seed():
    a = make_index(7)
    b = make_index(7)
    a.start_day()
    b.start_day()
    for _ in range(50):
        a.tick()
        b.tick()
    assert a.level == b.level
    assert [p["close"] for p in a.path] == [p["close"] for p in b.path]


def test_start_day_keeps_previous_close():
    idx = make_index()
    idx.start_day()
    for _ in range(20):
        idx.tick()
    close = idx.level
    idx.start_day()
    assert idx.open == close
    assert idx.prev_close == close
    assert idx.high == idx.low == close
    assert len(idx.path) == 1
