# -*- coding: utf-8 -*-
"""统计 5 万 AI 的画像分布、散户行为特征与一日交易行为（用于解释/调参）。

用法（项目根目录）：
    .venv\\Scripts\\python.exe scripts\\analyze_ai.py [--seed 20261214]
"""
from __future__ import annotations

import argparse
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from config import MarketConfig  # noqa: E402
from Market import ShareMarket   # noqa: E402


def quantiles(values, points=(0, 50, 90, 99, 100)):
    ordered = sorted(values)
    n = len(ordered)
    return [ordered[min(n - 1, int(n * p / 100))] for p in points]


def fmt_money(v):
    return f"{float(v):,.0f}"


def attention_bucket(attention: float) -> int:
    if attention < 0.2:
        return 0
    if attention < 0.5:
        return 1
    return 2


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=None)
    args = parser.parse_args(argv)
    cfg = MarketConfig(**({"seed": args.seed} if args.seed else {}))

    market = ShareMarket(cfg)
    market.build_market()
    ai = [market.accounts[k] for k in market.ai_accounts_keys]

    print("== 5 万 AI 账户画像 ==")
    print("画像人数:", dict(sorted(collections.Counter(a.persona for a in ai).items())))
    cash = [float(a.cash) for a in ai]
    holdings = [a.total_stocks for a in ai]
    print("现金 min/p50/p90/p99/max = " + " / ".join(fmt_money(x) for x in quantiles(cash)))
    print("持股 min/p50/p90/p99/max = " + " / ".join(f"{x:,}" for x in quantiles(holdings)))
    print("风险档位:", dict(sorted(collections.Counter(a.risk_preference for a in ai).items())))

    print("\n各画像的资产中位数：")
    print("persona | 人数 | 总资产中位 | 持股中位 | 风险中位")
    for persona in sorted(cfg.personas):
        group = [a for a in ai if a.persona == persona]
        if not group:
            continue
        wealth = sorted(float(a.get_portfolio_value(cfg.open_price)) for a in group)
        shares = sorted(a.total_stocks for a in group)
        risk = sorted(a.risk_preference for a in group)
        print(f"{persona:20s} | {len(group):5d} | {fmt_money(wealth[len(wealth)//2]):>10s} | "
              f"{shares[len(shares)//2]:>8,d} | {risk[len(risk)//2]}")

    # ---- 插桩：记录每个决策样本 ----
    model = market.trading_model
    orig_decide = model.decide
    samples = collections.Counter()
    actions = collections.Counter()
    lots = collections.defaultdict(list)
    aggr = collections.Counter()
    pnl_by = collections.defaultdict(list)      # (persona, side) -> [浮盈%]
    action_by_attention = collections.Counter()
    sample_by_attention = collections.Counter()
    progress_buckets = collections.Counter()

    def wrapped(account, engine, ctx):
        b = min(4, int(ctx.progress * 5))
        samples[b] += 1
        sample_by_attention[attention_bucket(ctx.attention)] += 1
        pnl = account.unrealized_pnl_pct(engine.current_price)
        spec = orig_decide(account, engine, ctx)
        if spec:
            progress_buckets[b] += 1
            actions[(account.persona, spec["side"])] += 1
            lots[account.persona].append(spec["quantity"] // cfg.lot_size)
            if spec.get("aggressive"):
                aggr[account.persona] += 1
            pnl_by[(account.persona, spec["side"])].append(pnl)
            action_by_attention[attention_bucket(ctx.attention)] += 1
        return spec

    model.decide = wrapped

    engine = market.engine
    index_open = market.index.level
    for _ in range(cfg.ticks_per_day):
        market.run_market()

    total_samples = sum(samples.values())
    total_actions = sum(progress_buckets.values())

    print("\n== 一个交易日的 AI 行为 ==")
    print(f"采样 {total_samples:,} 次 | 实际下单 {total_actions:,} 次（{total_actions/max(1,total_samples):.1%}）")
    print("日内活跃度（每 20% 时段的下单次数）：" +
          " | ".join(f"{i*20}-{(i+1)*20}%: {progress_buckets[i]}" for i in range(5)))
    print("关注度分组（<0.2 / 0.2-0.5 / >0.5）的下单次数：" +
          " | ".join(f"{k}: {action_by_attention[k]}（样本 {sample_by_attention[k]:,}）"
                     for k in range(3)))

    print("\n画像 | 下单 | 买 | 卖 | 平均手数 | 主动占比 | 卖出平均浮盈% | 买入平均浮盈%")
    for persona in sorted(cfg.personas):
        b = actions[(persona, "BUY")]
        s = actions[(persona, "SELL")]
        total = b + s
        if not total:
            continue
        avg_lot = sum(lots[persona]) / len(lots[persona]) if lots[persona] else 0
        sell_pnl = pnl_by[(persona, "SELL")]
        buy_pnl = pnl_by[(persona, "BUY")]
        sell_avg = sum(sell_pnl) / len(sell_pnl) if sell_pnl else 0.0
        buy_avg = sum(buy_pnl) / len(buy_pnl) if buy_pnl else 0.0
        print(f"{persona:20s} | {total:5d} | {b:5d} | {s:5d} | {avg_lot:7.1f} | "
              f"{aggr[persona]/total:5.0%} | {sell_avg:+11.2f} | {buy_avg:+12.2f}")

    # 处置效应检验：整体卖出中「浮盈卖出」的比例
    sell_pnls = []
    for persona in cfg.personas:
        sell_pnls.extend(pnl_by[(persona, "SELL")])
    if sell_pnls:
        gain_sells = sum(1 for p in sell_pnls if p > 0)
        print(f"\n处置效应：全部卖出中浮盈卖出占比 {gain_sells/len(sell_pnls):.1%}，"
              f"卖出时平均浮盈 {sum(sell_pnls)/len(sell_pnls):+.2f}%")

    path = [p["close"] for p in market.index.path]
    rets = [(b - a) / a for a, b in zip(path, path[1:])]
    print("\n== 大盘指数 ==")
    print(f"指数 {index_open:.2f} -> {market.index.level:.2f} | 当日 {market.index.day_change_pct:+.3f}% | "
          f"最高 {market.index.high:.2f} 最低 {market.index.low:.2f}")
    print(f"单 tick 最大变动 {max(abs(r) for r in rets) * 100:.4f}%（上限 {cfg.index_tick_pct*100:.3f}%）| "
          f"情绪 {market.sentiment:+.2f} | 消息 {market.news['text'] if market.news else '-'}")

    stats = market.behavior_stats
    print("\n== 订单生命周期 / 成交 ==")
    print(f"委托 {stats.get('orders', 0):,} | 撤单 {stats.get('cancel', 0):,} | 追价 {stats.get('chase', 0):,} | "
          f"新闻 {stats.get('news', 0)}")
    print(f"成交 {len(engine.trades):,} 笔 / {engine.vol:,} 股 / {float(engine.price_vol):,.0f} 元 | "
          f"换手率 {engine.vol / cfg.total_float_shares * 100:.2f}%")
    print(f"个股 开 {engine.open_price} 高 {engine.high_price} 低 {engine.low_price} 收 {engine.current_price} | "
          f"涨跌 {float((engine.current_price - engine.open_price) / engine.open_price * 100):+.2f}% | "
          f"变动 {sum(1 for i in range(1, len(engine.price_path)) if engine.price_path[i]['close'] != engine.price_path[i-1]['close'])}/{len(engine.price_path)-1} tick")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
