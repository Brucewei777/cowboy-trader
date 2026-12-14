# -*- coding: utf-8 -*-
"""无界面模拟：跑 N 个交易日，输出行情/大盘/画像行为/换手/守恒报告。

用法示例：
    .venv\\Scripts\\python.exe scripts\\run_sim.py --days 3
    .venv\\Scripts\\python.exe scripts\\run_sim.py --days 3 --accounts-per-tick 1500 --seed 123

调参用：MarketConfig 的常用字段都可以用 ``--字段名 值`` 覆盖。
"""
from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from config import MarketConfig  # noqa: E402
from Market import ShareMarket   # noqa: E402


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Cowboy 市场模拟 / 调参")
    parser.add_argument("--days", type=int, default=3)
    parser.add_argument("--accounts", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    for field, ftype in [
        ("accounts_per_tick", int), ("ticks_per_day", int),
        ("index_tick_pct", float), ("size_pct_base", float), ("size_pct_max", float),
        ("activity_open_boost", float), ("activity_close_boost", float),
        ("news_prob_per_tick", float), ("anchor", float),
    ]:
        parser.add_argument(f"--{field.replace('_', '-')}", dest=field, type=ftype, default=None)
    return parser.parse_args(argv)


def build_config(args) -> MarketConfig:
    overrides = {}
    for field in ("seed", "accounts_per_tick", "ticks_per_day", "index_tick_pct",
                  "size_pct_base", "size_pct_max", "activity_open_boost",
                  "activity_close_boost", "news_prob_per_tick"):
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
          f"每日 {cfg.ticks_per_day} tick | 指数每 tick ±{cfg.index_tick_pct * 100:.3f}%")

    t0 = time.perf_counter()
    market = ShareMarket(cfg)
    market.build_market()
    init_seconds = time.perf_counter() - t0

    money0, stocks0 = money_and_stocks(market)
    persona_counts = Counter(a.persona for a in market.accounts.values()
                             if a is not market.master_account)
    print(f"== 初始化 == {init_seconds:.2f}s | 账户 {len(market.accounts)} | 画像 {dict(persona_counts)}")
    print(f"           指数 {market.index.level:.2f} | 全市场货币 {float(money0):,.0f} 元 | "
          f"股票 {stocks0:,} 股")

    index_returns = []
    for day in range(min(args.days, len(market.date_array))):
        if day > 0:
            market.date_index = day
            market.build_market(market.last_close)
        date_label = market.date_array[min(market.date_index, len(market.date_array) - 1)] \
            if market.date_index >= 0 else market.date_array[0]
        money_before, stocks_before = money_and_stocks(market)
        engine = market.engine
        open_price = engine.open_price
        index_open = market.index.level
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

        path = [p["close"] for p in market.index.path]
        day_returns = [(b - a) / a for a, b in zip(path, path[1:])]
        index_returns.extend(day_returns)
        idx_change = (market.index.level - index_open) / index_open * 100

        print(f"\n-- 第 {day + 1} 天 {date_label} | {tick_seconds:.2f}s --")
        print(f"  个股 开{open_price} 高{engine.high_price} 低{engine.low_price} 收{engine.current_price} "
              f"| 涨跌 {change:+.2f}% | 振幅 {amplitude:.2f}%")
        print(f"  大盘 {index_open:.2f} -> {market.index.level:.2f} | 涨跌 {idx_change:+.3f}% | "
              f"情绪 {market.sentiment:+.2f} | 消息 {market.news['text'] if market.news else '-'}")
        print(f"  成交 {summary['trades']} 笔 / {volume:,} 股 / {float(engine.price_vol):,.0f} 元 | "
              f"换手率 {turnover:.3f}% | 价格变动 {sum(1 for i in range(1, len(engine.price_path)) if engine.price_path[i]['close'] != engine.price_path[i-1]['close'])}")
        behavior = summary["behavior"]
        print(f"  AI 行为 委托 {behavior.get('orders', 0):,}（买 {behavior.get('buy', 0):,} / "
              f"卖 {behavior.get('sell', 0):,}，主动 {behavior.get('aggressive', 0):,}）| "
              f"撤单 {behavior.get('cancel', 0):,} | 追价 {behavior.get('chase', 0):,} | "
              f"消息 {behavior.get('news', 0)}")
        print(f"  画像动作 {dict(market.persona_actions)}")
        print(f"  守恒 货币 Δ={float(money_after - money_before):,.2f} | 股票 Δ={stocks_after - stocks_before} | "
              f"负值账户 {negatives(market)}")
        print(f"  盘口 买卖档数 {len(engine.bids)}/{len(engine.asks)} | "
              f"挂单量 买 {sum(o.remaining for d in engine.bids.values() for o in d):,} / "
              f"卖 {sum(o.remaining for d in engine.asks.values() for o in d):,} | "
              f"未成交竞价 {sum(len(v) for v in engine.user_orders.values())}")

        market.close_market()
        money_close, stocks_close = money_and_stocks(market)
        frozen_cash = sum(1 for a in market.accounts.values() if a.freeze_cash != 0)
        frozen_stock = sum(1 for a in market.accounts.values() if a.freeze_stock != 0)
        print(f"  收盘 货币 Δ={float(money_close - money_before):,.2f} | 股票 Δ={stocks_close - stocks_before} | "
              f"冻结未清 {frozen_cash}/{frozen_stock} | 收盘价 {market.last_close}")

    final_money, final_stocks = money_and_stocks(market)
    print("\n== 汇总 ==")
    print(f"货币总变化 {float(final_money - money0):,.2f}（应为 0）")
    print(f"股票总变化 {final_stocks - stocks0}（应为 0）")
    print(f"负值账户 {negatives(market)}")
    if index_returns:
        peak = max(abs(r) for r in index_returns)
        print(f"指数单 tick 最大变动 {peak * 100:.4f}%（上限 {cfg.index_tick_pct * 100:.3f}%，"
              f"{'OK' if peak <= cfg.index_tick_pct + 1e-12 else '超限!'}）")
        print(f"指数累计变化 {(market.index.level / cfg.index_base - 1) * 100:+.3f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
