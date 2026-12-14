"""S04: full-market simulation, 3 simulated days x 300 run_market() ticks.

Measures, at open / after ticks / after close:
  * total money   sum(cash + freeze_cash)
  * total shares  sum(tradable + untradable + freeze_stock)
  * negative-field account counts
  * engine trade count / volume / price range
  * engine order-book size, leaked orders and stranded frozen cash

No MainUI, no destroy_market -> no project file is written.
"""
import contextlib
import io
import os
import random
import sys
import time
from decimal import Decimal

sys.path.insert(0, r"C:\private\Work\Cowboy\_audit")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

app = QApplication([])

from common import book_orders

from Market import ShareMarket
from DealMaker import StockMatchingEngine

SEED = 20261214
DAYS = 3
TICKS = 300
random.seed(SEED)
import numpy as np
np.random.seed(SEED)

D = Decimal


def account_stats(market):
    s = {
        "money": D(0), "cash": D(0), "freeze_cash": D(0),
        "shares": 0, "tradable": 0, "untradable": 0, "freeze_stock": 0,
        "neg_cash": 0, "neg_freeze_cash": 0, "neg_tradable": 0,
        "neg_freeze_stock": 0, "neg_total_shares": 0,
        "stranded_freeze_cash_accts": 0,
    }
    for a in market.accounts.values():
        cash, fcash = a.cash, a.freeze_cash
        tr, un, fs = a.tradable_stocks, a.untradable_stocks, a.freeze_stock
        s["cash"] += cash
        s["freeze_cash"] += fcash
        s["money"] += cash + fcash
        s["tradable"] += tr
        s["untradable"] += un
        s["freeze_stock"] += fs
        s["shares"] += tr + un + fs
        s["neg_cash"] += cash < 0
        s["neg_freeze_cash"] += fcash < 0
        s["neg_tradable"] += tr < 0
        s["neg_freeze_stock"] += fs < 0
        s["neg_total_shares"] += (tr + un + fs) < 0
        s["stranded_freeze_cash_accts"] += fcash > 0
    return s


def engine_stats(engine):
    in_book = book_orders(engine)
    leaked = [(o.order_id, o.side, o.price, o.quantity)
              for oid, o in engine.orders.items()
              if oid not in in_book and o.quantity > 0]
    leaked_buy_value = sum((o.price * o.quantity for o in engine.orders.values()
                            if o.order_id not in in_book and o.quantity > 0 and o.side == "BUY"), D(0))
    book_qty = sum(o.quantity for d in engine.bids.values() for o in d) + \
               sum(o.quantity for d in engine.asks.values() for o in d)
    prices = [t["price"] for t in engine.trades]
    qty = sum(t["qty"] for t in engine.trades)
    val = sum((t["price"] * t["qty"] for t in engine.trades), D(0))
    return {
        "orders_created": engine.next_order_id,
        "trades": len(engine.trades),
        "trade_qty": qty,
        "trade_value": val,
        "price_min": min(prices) if prices else None,
        "price_max": max(prices) if prices else None,
        "current": engine.current_price,
        "high": engine.high_price, "low": engine.low_price,
        "level_count": len(engine.bids) + len(engine.asks),
        "book_qty": book_qty,
        "book_orders": len(in_book),
        "leaked_n": len(leaked),
        "leaked_qty": sum(o[3] for o in leaked),
        "leaked_buy_value": leaked_buy_value,
        "leaked_sample": leaked[:3],
    }


def print_stats(tag, es, as_):
    print(f"  {tag}")
    print(f"    money={as_['money']}  (cash={as_['cash']} freeze_cash={as_['freeze_cash']})")
    print(f"    shares={as_['shares']}  (tradable={as_['tradable']} untradable={as_['untradable']} "
          f"freeze_stock={as_['freeze_stock']})")
    print(f"    negatives: cash={as_['neg_cash']} freeze_cash={as_['neg_freeze_cash']} "
          f"tradable={as_['neg_tradable']} freeze_stock={as_['neg_freeze_stock']} "
          f"total_shares={as_['neg_total_shares']} | accts with freeze_cash>0={as_['stranded_freeze_cash_accts']}")
    if es:
        print(f"    engine: orders_created={es['orders_created']} trades={es['trades']} "
              f"trade_qty={es['trade_qty']} trade_value={es['trade_value']}")
        print(f"            price current={es['current']} high={es['high']} low={es['low']} "
              f"trade_min={es['price_min']} trade_max={es['price_max']}")
        print(f"            book levels={es['level_count']} book_qty={es['book_qty']} "
              f"book_orders={es['book_orders']} leaked_n={es['leaked_n']} leaked_qty={es['leaked_qty']} "
              f"leaked_buy_value={es['leaked_buy_value']} sample={es['leaked_sample']}")


t_all = time.time()
market = ShareMarket()
market.date_index = -1
t0 = time.time()
market.build_market(D("7.22"))
market.date_index = 0  # same as MainUI.line 299: day 1 is date_array[0]
print(f"[setup] 50000 AI accounts generated in {time.time()-t0:.2f}s, "
      f"engine open={market.engine.current_price}, date_array[0..2]={market.date_array[:3]}")
s0 = account_stats(market)
trans = [a for a in market.accounts.values() if a.untradable_stocks or a.freeze_stock]
print(f"[setup] money={s0['money']} shares={s0['shares']} accounts={len(market.accounts)} "
      f"engine.time_span={market.engine.time_span}")

# scale diagnostics
cash_top = sorted((a.cash for a in market.accounts.values()), reverse=True)[:3]
print(f"[scale] top-3 cash accounts={[str(x) for x in cash_top]}")
print(f"[scale] total AI cash={s0['cash']} vs float market cap at 7.22 = "
      f"{D('7.22') * s0['shares']}")

for day in range(DAYS):
    print()
    print("=" * 100)
    print(f"DAY {day}  (date_index={market.date_index}, simulated date={market.date_array[market.date_index]})")
    print("=" * 100)
    pre = account_stats(market)
    print_stats("open", None, pre)

    noise = io.StringIO()
    t0 = time.time()
    with contextlib.redirect_stdout(noise):
        for _ in range(TICKS):
            market.run_market()
    dt = time.time() - t0
    es = engine_stats(market.engine)
    post = account_stats(market)
    print_stats(f"after {TICKS} ticks ({dt:.2f}s)", es, post)
    print(f"    delta vs open: money={post['money']-pre['money']} shares={post['shares']-pre['shares']}")
    n = noise.getvalue()
    print(f"    suppressed prints: 卖出失败={n.count('卖出失败')} 买入失败={n.count('买入失败')} "
          f"why?={n.count('why?')} 卖出成功={n.count('卖出成功')}")

    close_price = market.engine.current_price
    market.close_market()
    closed = account_stats(market)
    print_stats("after close_market()", None, closed)
    print(f"    delta close vs post-ticks: money={closed['money']-post['money']} "
          f"shares={closed['shares']-post['shares']}")
    print(f"    delta close vs open:      money={closed['money']-pre['money']} "
          f"shares={closed['shares']-pre['shares']}")
    print(f"    closed freeze_cash stranded={closed['freeze_cash']} "
          f"neg_freeze_stock={closed['neg_freeze_stock']} neg_tradable={closed['neg_tradable']}")

    if day < DAYS - 1:
        market.date_index += 1
        market.build_market(close_price)
        print(f"    rebuilt engine for next day at open={market.engine.current_price}; "
              f"old engine trades/orders/time_array discarded")
        nxt = account_stats(market)
        print(f"    next-open (same accounts, fresh engine) money={nxt['money']} shares={nxt['shares']} "
              f"neg_tradable={nxt['neg_tradable']} neg_freeze_stock={nxt['neg_freeze_stock']}")

print()
print(f"[done] total wall time {time.time()-t_all:.2f}s")
