# -*- coding: utf-8 -*-
"""无界面模拟：跑 N 个交易日，输出行情、换手率、守恒与性能报告。

用法示例：
    .venv\\Scripts\\python.exe scripts\\run_sim.py --days 3
    .venv\\Scripts\\python.exe scripts\\run_sim.py --days 3 --accounts-per-tick 200 --cash-unit 5000

调参用：所有 MarketConfig 字段都可以用 ``--字段名 值`` 覆盖。
"""
from __future__ import annotations

import argparse
import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from config import MarketConfig  # noqa: E402
from Market import ShareMarket   # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Cowboy 市场模拟 / 调参")
    parser.add_argument("--days", type=int, default=3, help="模拟天数")
    parser.add_argument("--accounts", type=int, default=None, help="AI 账户数（默认用 config）")
    parser.add_argument("--seed", type=int, default=None)
    for field, ftype in [
        ("accounts_per_tick", int), ("ticks_per_day", int), ("cash_unit", int),
        ("p_aggressive", float), ("size_pct_base", float), ("size_pct_max", float),
        ("aggressive_ticks", int), ("passive_ticks", int),
        ("anchor_revert_pct", float), ("anchor_revert_strength", float),
    ]:
        parser.add_argument(f"--{field.replace('_', '-')}", dest=field, type=ftype, default=None)
    return parser.parse_args(argv)


def build_config(args) -> MarketConfig:
    overrides = {}
    for field in ("seed", "accounts_per_tick", "ticks_per_day", "cash_unit",
                  "p_aggressive", "size_pct_base", "size_pct_max",
                  "aggressive_ticks", "passive_ticks",
                  "anchor_revert_pct", "anchor_revert_strength"):
        value = getattr(args, field, None)
        if value is not None:
            overrides[field] = value
    if args.accounts is not None:
        overrides["ai_accounts"] = args.accounts
    if args.days is not None:
        overrides["days"] = max(args.days, 1)
    return MarketConfig(**overrides)


def money_and_stocks(market: ShareMarket):
    money = sum((a.cash + a.freeze_cash for a in market.accounts.values()), Decimal("0"))
    stocks = sum(a.total_stocks for a in market.accounts.values())
    return money, stocks


def negatives(market: ShareMarket):
    fields = ("cash", "freeze_cash", "tradable_stocks", "untradable_stocks", "freeze_stock")
    return {f: sum(1 for a in market.accounts.values() if getattr(a, f) < 0) for f in fields}


def main(argv=None) -> int:
    args = parse_args(argv)
    cfg = build_config(args)
    print(f"== 配置 == AI 账户 {cfg.ai_accounts} | 每 tick {cfg.accounts_per_tick} 个 | "
          f"每日 {cfg.ticks_per_day} tick | 现金档位×{cfg.cash_unit} | 主动概率 {cfg.p_aggressive}")

    t0 = time.perf_counter()
    market = ShareMarket(cfg)
    market.build_market()
    init_seconds = time.perf_counter() - t0

    money0, stocks0 = money_and_stocks(market)
    float_value = Decimal(stocks0) * cfg.open_price
    ai_cash = sum((a.cash + a.freeze_cash for k, a in market.accounts.items()
                   if k != str(market.master_account.user_id)), Decimal("0"))
    zero_share = sum(1 for k, a in market.accounts.items()
                     if k != str(market.master_account.user_id) and a.total_stocks == 0)
    print(f"== 初始化 == {init_seconds:.2f}s | 账户 {len(market.accounts)} | 0 持股 {zero_share} | "
          f"AI 现金/AI 流通市值 = {float(ai_cash) / float(Decimal(cfg.ai_shares_total) * cfg.open_price):.2f}")
    print(f"           全市场货币 {float(money0):,.0f} 元 | 股票 {stocks0:,} 股 | 市值@开盘 {float(float_value):,.0f} 元")

    for day in range(min(args.days, len(market.date_array))):
        if day > 0:
            market.date_index = day
            market.build_market(market.last_close)
        money_before, stocks_before = money_and_stocks(market)
        engine = market.engine
        open_price = engine.open_price
        tick_start = time.perf_counter()
        for _ in range(cfg.ticks_per_day):
            market.run_market()
        tick_seconds = time.perf_counter() - tick_start
        summary = market.summary()
        volume = engine.vol
        turnover = volume / cfg.total_float_shares * 100
        change = float((engine.current_price - open_price) / open_price * 100)
        amplitude = float((engine.high_price - engine.low_price) / open_price * 100)
        money_after, stocks_after = money_and_stocks(market)
        print(f"\n-- 第 {day + 1} 天 {market.date_array[market.date_index]} | {tick_seconds:.2f}s --")
        print(f"  价格 开{open_price} 高{engine.high_price} 低{engine.low_price} 收{engine.current_price} "
              f"| 涨跌 {change:+.2f}% | 振幅 {amplitude:.2f}%")
        print(f"  成交 {summary['trades']} 笔 / {volume:,} 股 / {float(engine.price_vol):,.0f} 元 | "
              f"换手率 {turnover:.3f}% | 价格变动次数 "
              f"{sum(1 for i in range(1, len(engine.price_path)) if engine.price_path[i]['close'] != engine.price_path[i-1]['close'])}")
        print(f"  守恒 货币 Δ={float(money_after - money_before):,.2f} | 股票 Δ={stocks_after - stocks_before} | "
              f"负值账户 {negatives(market)}")
        print(f"  盘口 买卖档数 {len(engine.bids)}/{len(engine.asks)} | "
              f"挂单量 买 {sum(o.remaining for d in engine.bids.values() for o in d):,} / "
              f"卖 {sum(o.remaining for d in engine.asks.values() for o in d):,}")

        market.close_market()
        money_close, stocks_close = money_and_stocks(market)
        frozen_cash = sum(1 for a in market.accounts.values() if a.freeze_cash != 0)
        frozen_stock = sum(1 for a in market.accounts.values() if a.freeze_stock != 0)
        print(f"  收盘 货币 Δ={float(money_close - money_before):,.2f} | 股票 Δ={stocks_close - stocks_before} | "
              f"冻结未清 {frozen_cash}/{frozen_stock} | 收盘价 {market.last_close}")

    print("\n== 汇总 ==")
    print(f"货币总变化 {float(money_and_stocks(market)[0] - money0):,.2f}（应为 0）")
    print(f"股票总变化 {money_and_stocks(market)[1] - stocks0}（应为 0）")
    print(f"负值账户 {negatives(market)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
