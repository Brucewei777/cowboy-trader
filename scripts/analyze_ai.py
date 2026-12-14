# -*- coding: utf-8 -*-
"""统计 5 万 AI 账户在一日内的交易行为（用于解释/调参）。

用法（项目根目录）：
    .venv\\Scripts\\python.exe scripts\\analyze_ai.py [--days 1] [--seed 20261214]
"""
from __future__ import annotations

import argparse
import collections
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from config import MarketConfig  # noqa: E402
from Market import ShareMarket   # noqa: E402


def quantiles(values, points=(0, 50, 90, 99, 100)):
    ordered = sorted(values)
    n = len(ordered)
    out = []
    for p in points:
        idx = min(n - 1, int(n * p / 100))
        out.append(ordered[idx])
    return out


def fmt_money(v) -> str:
    return f"{float(v):,.0f}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=1)
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args(argv)

    cfg = MarketConfig(**({"seed": args.seed} if args.seed else {}))
    market = ShareMarket(cfg)
    market.build_market()
    ai = [market.accounts[k] for k in market.ai_accounts_keys]
    master_id = str(market.master_account.user_id)

    print("== 5 万 AI 账户画像 ==")
    cash = [float(a.cash) for a in ai]
    holdings = [a.total_stocks for a in ai]
    print(f"账户数 {len(ai)}；现金 min/p50/p90/p99/max = " +
          " / ".join(fmt_money(x) for x in quantiles(cash)))
    print("持股   min/p50/p90/p99/max = " + " / ".join(f"{x:,}" for x in quantiles(holdings)))
    print("风险档位分布:", dict(sorted(collections.Counter(a.risk_preference for a in ai).items())))
    model = market.trading_model
    tiers = collections.Counter()
    for a in ai:
        tiers[model._tier(a.get_portfolio_value(cfg.open_price))] += 1
    print("财富分层（0=≥1000万, 1=≥500万, 2=≥100万, 3=其他）:", dict(sorted(tiers.items())))

    # 插桩：记录每次决策
    stats = collections.Counter()
    lots = {"BUY": [], "SELL": []}
    seconds = {"BUY": 0, "SELL": 0}
    orig_decide = model.decide

    def wrapped(account, engine):
        spec = orig_decide(account, engine)
        tier = model._tier(account.get_portfolio_value(engine.current_price))
        if spec is None:
            stats[("HOLD", "-", tier)] += 1
            return None
        best_bid, best_ask = engine.best_bid_price(), engine.best_ask_price()
        side = spec["side"]
        if side == "BUY":
            aggressive = (best_ask is not None and spec["price"] >= best_ask) or \
                         (best_ask is None and spec["price"] > engine.current_price)
        else:
            aggressive = (best_bid is not None and spec["price"] <= best_bid) or \
                         (best_bid is None and spec["price"] < engine.current_price)
        stats[(side, "AGGR" if aggressive else "PASS", tier)] += 1
        lots[side].append(spec["quantity"] // cfg.lot_size)
        seconds[side] += 1
        return spec

    model.decide = wrapped
    engine = market.engine
    for _ in range(cfg.ticks_per_day):
        market.run_market()

    decisions = sum(stats.values())
    buys = sum(v for (k, _a, _t), v in stats.items() if k == "BUY")
    sells = sum(v for (k, _a, _t), v in stats.items() if k == "SELL")
    holds = decisions - buys - sells
    aggr_buy = sum(v for (k, p, tier), v in stats.items() if k == "BUY" and p == "AGGR")
    aggr_sell = sum(v for (k, p, tier), v in stats.items() if k == "SELL" and p == "AGGR")

    def avg(lst):
        return sum(lst) / len(lst) if lst else 0

    print("\n== 一个交易日的 AI 行为 ==")
    print(f"采样决策 {decisions:,} 次（每 tick {cfg.accounts_per_tick} 个账户 × {cfg.ticks_per_day} tick）")
    print(f"观望 {holds:,} ({holds/decisions:.1%}) | 买入 {buys:,} ({buys/decisions:.1%}) | "
          f"卖出 {sells:,} ({sells/decisions:.1%})")
    print(f"其中主动单：买 {aggr_buy:,} ({aggr_buy/buys:.0%}) / 卖 {aggr_sell:,} ({aggr_sell/sells:.0%})")
    print(f"单笔手数（买）: 平均 {avg(lots['BUY']):.1f} 手，中位 {sorted(lots['BUY'])[len(lots['BUY'])//2] if lots['BUY'] else 0} 手；"
          f"（卖）平均 {avg(lots['SELL']):.1f} 手，中位 {sorted(lots['SELL'])[len(lots['SELL'])//2] if lots['SELL'] else 0} 手")
    print(f"下单量合计：买 {sum(l * cfg.lot_size for l in lots['BUY']):,} 股 / "
          f"卖 {sum(l * cfg.lot_size for l in lots['SELL']):,} 股")
    print(f"成交：{len(engine.trades):,} 笔 / {engine.vol:,} 股 / {float(engine.price_vol):,.0f} 元 | "
          f"换手率 {engine.vol / cfg.total_float_shares * 100:.2f}% | 成交/委托 ≈ {engine.vol / max(1, sum(l * cfg.lot_size for l in lots['BUY'])):.0%}")
    print(f"价格：开 {engine.open_price} 高 {engine.high_price} 低 {engine.low_price} 收 {engine.current_price} | "
          f"涨跌 {float((engine.current_price - engine.open_price) / engine.open_price * 100):+.2f}% | "
          f"变动 {sum(1 for i in range(1, len(engine.price_path)) if engine.price_path[i]['close'] != engine.price_path[i-1]['close'])}/{len(engine.price_path)-1} tick")

    print("\n== 按财富分层的方向概率（实测下单占比） ==")
    print("tier | 观望 | 买入 | 卖出 | 买/卖比")
    for tier in range(4):
        total = sum(v for (k, _a, t), v in stats.items() if t == tier)
        if not total:
            continue
        b = sum(v for (k, _a, t), v in stats.items() if k == "BUY" and t == tier)
        s = sum(v for (k, _a, t), v in stats.items() if k == "SELL" and t == tier)
        h = total - b - s
        print(f"  {tier}  | {h/total:5.0%} | {b/total:5.0%} | {s/total:5.0%} | {b/max(1,s):.2f}")

    print("\n== 配置参数 ==")
    print(f"每 tick 采样 {cfg.accounts_per_tick} 个账户 | 主动概率 {cfg.p_aggressive} | "
          f"主动穿价 {cfg.aggressive_ticks} 档 | 被动离价 {cfg.passive_ticks} 档 | "
          f"单笔仓位 {cfg.size_pct_base:.3f}×风险档（上限 {cfg.size_pct_max:.0%}）")
    print(f"锚定回归：偏离 {cfg.anchor_revert_pct:.1%} 触发，强度 {cfg.anchor_revert_strength}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
