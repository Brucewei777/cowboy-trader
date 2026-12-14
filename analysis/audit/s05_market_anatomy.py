"""S05: anatomy of 3 simulated days (item 5 + full-simulation confirmation of item 2).

Answers:
  * how many trades actually happen, at which prices, from which aggressor side
  * does current_price ever move
  * does the passive-sell double deduction explain the measured share loss
  * is the item-1 multi-level bug exercised in the real simulation
  * book composition: AI limit prices are never on the marketable side of current
"""
import contextlib
import io
import os
import random
import sys
from collections import Counter
from decimal import Decimal

sys.path.insert(0, r"C:\private\Work\Cowboy\_audit")
from common import SRC  # noqa: F401
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

app = QApplication([])

from Market import ShareMarket

SEED = 20261214
DAYS = 3
TICKS = 300
random.seed(SEED)
import numpy as np
np.random.seed(SEED)
D = Decimal


def shares_total(market):
    return sum(a.tradable_stocks + a.untradable_stocks + a.freeze_stock
               for a in market.accounts.values())


def money_total(market):
    return sum((a.cash + a.freeze_cash for a in market.accounts.values()), D(0))


market = ShareMarket()
market.date_index = -1
market.build_market(D("7.22"))
market.date_index = 0  # same as MainUI.line 299: day 1 is date_array[0]
print(f"initial engine open={market.engine.open_price} current={market.engine.current_price} "
      f"accounts={len(market.accounts)} time_span={market.engine.time_span}min")

for day in range(DAYS):
    e = market.engine
    before_shares = shares_total(market)
    before_money = money_total(market)
    price_trace = []
    noise = io.StringIO()
    with contextlib.redirect_stdout(noise):
        for _ in range(TICKS):
            p0 = e.current_price
            market.run_market()
            price_trace.append((p0, e.current_price))

    trades = e.trades
    qty_by_aggr = Counter()
    levels_by_aggr = {}
    for t in trades:
        side = "BUY" if t["aggressor_id"] == t["buy_id"] else "SELL"
        qty_by_aggr[side] += t["qty"]
        levels_by_aggr.setdefault(t["aggressor_id"], set()).add(t["price"])
    after_shares = shares_total(market)
    after_money = money_total(market)
    n_orders = e.next_order_id - 1
    bid_qty = sum(o.quantity for d in e.bids.values() for o in d)
    ask_qty = sum(o.quantity for d in e.asks.values() for o in d)

    print()
    print("=" * 100)
    print(f"DAY {day}  simulated_date={market.date_array[market.date_index]}  "
          f"open={e.open_price}  trades={len(trades)}  orders={n_orders}")
    print("=" * 100)
    print(f"  aggressor mixes: BUY fills={qty_by_aggr['BUY']} shares / {sum(1 for t in trades if t['aggressor_id']==t['buy_id'])} trades ; "
          f"SELL fills={qty_by_aggr['SELL']} shares / {sum(1 for t in trades if t['aggressor_id']==t['sell_id'])} trades")
    print(f"  execution prices={sorted(set(t['price'] for t in trades))} "
          f"current changes={sum(1 for a,b in price_trace if a != b)}/{TICKS} "
          f"current seen={sorted(set(p for pair in price_trace for p in pair))}")
    print(f"  high/low={e.high_price}/{e.low_price} vol={e.vol} "
          f"turnover(vol/3.11e8)={float(e.vol)/3.11e8:.6f}")
    print(f"  distinct price levels per aggressor: "
          f"{dict(Counter(len(v) for v in levels_by_aggr.values()))} "
          f"max={max((len(v) for v in levels_by_aggr.values()), default=0)}")
    print(f"  book: {len(e.bids)} bid levels / {len(e.asks)} ask levels ; "
          f"bids top=" + ", ".join(f"{p}x{sum(o.quantity for o in d)}"
                                    for p, d in sorted(e.bids.items(), reverse=True)[:4]) +
          " ; asks top=" + ", ".join(f"{p}x{sum(o.quantity for o in d)}"
                                      for p, d in sorted(e.asks.items())[:4]))
    print(f"  resting qty bids={bid_qty} asks={ask_qty}")
    print(f"  money delta={after_money - before_money}  shares delta={after_shares - before_shares}")
    print(f"  predicted share destruction from aggressor-BUY fills (passive-sell double deduction)"
          f" = -{qty_by_aggr['BUY']} ; actual = {after_shares - before_shares} "
          f"=> {'MATCH' if (after_shares - before_shares) == -qty_by_aggr['BUY'] else 'MISMATCH'}")
    print(f"  suppressed prints: 卖出成功={noise.getvalue().count('卖出成功')} "
          f"卖出失败={noise.getvalue().count('卖出失败')} 买入失败={noise.getvalue().count('买入失败')} "
          f"why?={noise.getvalue().count('why?')}")

    close_price = e.current_price
    market.close_market()
    n_neg_fs = sum(1 for a in market.accounts.values() if a.freeze_stock < 0)
    print(f"  after close: shares={shares_total(market)} (delta vs pre-close "
          f"{shares_total(market) - after_shares}), accounts with freeze_stock<0={n_neg_fs}, "
          f"sum(freeze_stock)={sum(a.freeze_stock for a in market.accounts.values())}")

    if day < DAYS - 1:
        market.date_index += 1
        market.build_market(close_price)

print()
print("Interpretation: AI BUY limit = current - delta and AI SELL limit = current + delta")
print("(delta in {0,0.01..0.05}), so neither side is ever marketable except delta=0;")
print("all executions print at the current price, which therefore never changes.")
