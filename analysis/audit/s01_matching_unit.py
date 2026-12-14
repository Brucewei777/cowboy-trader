"""S01: matching-engine unit probes.

Covers:
  A/B  add_limit_order residual bug across multiple price levels (item 1)
  C    same scenario with only 2 levels (bug does NOT bite, for contrast)
  D    FIFO at one price level
  E    cross-price execution
  F    fully-filled aggressor left in engine.orders
  G    get_orderbook best_bid wrong due to dict insertion order
  H    6 price levels (top-5 truncation does not block execution)
  I    cancel_order of a resting order does not release frozen assets
"""
import sys
from decimal import Decimal

sys.path.insert(0, r"C:\private\Work\Cowboy\_audit")
from common import new_engine, new_account, attach, book_orders, leaked_orders, fmt

D = Decimal


def show_book(e, tag):
    bids = {str(p): sum(o.quantity for o in d) for p, d in e.bids.items() if d}
    asks = {str(p): sum(o.quantity for o in d) for p, d in e.asks.items() if d}
    print(f"  [{tag}] bids={bids} asks={asks} current={e.current_price}")
    print(f"  [{tag}] bid_prices={[str(x) for x in e.bid_prices]} ask_prices={[str(x) for x in e.ask_prices]}")
    print(f"  [{tag}] orders_in_dict={len(e.orders)} in_book={len(book_orders(e))} "
          f"leaked={[(o.order_id, str(o.price), o.quantity) for o in leaked_orders(e)]}")


print("=" * 78)
print("A. item1: 3 passive bids 30@7.10 / 30@7.05 / 30@7.00, aggressive SELL 100@6.90")
print("   correct limit-order-book result: 90 traded (30+30+30), 10 rests at 6.90")
print("=" * 78)
e = new_engine()
accts = [new_account("1000000", 1000) for _ in range(3)]
attach(e, accts)
e.add_limit_order("BUY", D("7.10"), 30, str(accts[0].user_id))
e.add_limit_order("BUY", D("7.05"), 30, str(accts[1].user_id))
e.add_limit_order("BUY", D("7.00"), 30, str(accts[2].user_id))
print("  before:", [str(p) for p in e.bid_prices], "bid qty:",
      {str(p): sum(o.quantity for o in e.bids[p]) for p in e.bid_prices})
t = e.add_limit_order("SELL", D("6.90"), 100, str(accts[0].user_id))
print(f"  trades={len(t)} traded_qty={sum(x['qty'] for x in t)} "
      f"detail={[(str(x['price']), x['qty']) for x in t]}")
print(f"  residual expected=10 listed? asks={{{', '.join(f'{p}:{sum(o.quantity for o in d)}' for p,d in e.asks.items() if d)}}}")
show_book(e, "A")

print()
print("=" * 78)
print("B. item1 mirror: 3 passive asks 30@7.10/7.05/7.00, aggressive BUY 100@7.30")
print("   correct result: 90 traded, 10 rests at 7.30")
print("=" * 78)
e = new_engine()
accts = [new_account("1000000", 1000) for _ in range(3)]
attach(e, accts)
e.add_limit_order("SELL", D("7.10"), 30, str(accts[0].user_id))
e.add_limit_order("SELL", D("7.05"), 30, str(accts[1].user_id))
e.add_limit_order("SELL", D("7.00"), 30, str(accts[2].user_id))
t = e.add_limit_order("BUY", D("7.30"), 100, str(accts[0].user_id))
print(f"  trades={len(t)} traded_qty={sum(x['qty'] for x in t)} "
      f"detail={[(str(x['price']), x['qty']) for x in t]}")
print(f"  residual expected=10 listed? bids={{{', '.join(f'{p}:{sum(o.quantity for o in d)}' for p,d in e.bids.items() if d)}}}")
show_book(e, "B")

print()
print("=" * 78)
print("C. contrast: only 2 passive bids 30+30, aggressive SELL 100@6.90")
print("   buggy local remainder=10 > 0, so order is appended and quantity"
      " is corrected to 40 -> result is right here")
print("=" * 78)
e = new_engine()
accts = [new_account("1000000", 1000) for _ in range(2)]
attach(e, accts)
e.add_limit_order("BUY", D("7.10"), 30, str(accts[0].user_id))
e.add_limit_order("BUY", D("7.05"), 30, str(accts[1].user_id))
t = e.add_limit_order("SELL", D("6.90"), 100, str(accts[0].user_id))
print(f"  trades={len(t)} traded_qty={sum(x['qty'] for x in t)}")
show_book(e, "C")

print()
print("=" * 78)
print("D. FIFO at same price: asks 7.10: A=40 then B=40; aggressive BUY 60")
print("=" * 78)
e = new_engine()
A, B = new_account("1000000", 1000), new_account("1000000", 1000)
attach(e, [A, B])
e.add_limit_order("SELL", D("7.10"), 40, str(A.user_id))
e.add_limit_order("SELL", D("7.10"), 40, str(B.user_id))
t = e.add_limit_order("BUY", D("7.10"), 60, str(A.user_id))
print(f"  trades={[(x['sell_id'], x['qty']) for x in t]}  (expect first seller order 1 qty40, second order 2 qty20)")
print(f"  asks left: {[(o.order_id, o.quantity) for o in e.asks[D('7.10')]]}")

print()
print("=" * 78)
print("E. cross-price: resting ask 7.05 then aggressive BUY @7.10 -> must trade at 7.05")
print("=" * 78)
e = new_engine()
A, B = new_account("1000000", 1000), new_account("1000000", 1000)
attach(e, [A, B])
e.add_limit_order("SELL", D("7.05"), 50, str(B.user_id))
t = e.add_limit_order("BUY", D("7.10"), 20, str(A.user_id))
print(f"  trades={[(str(x['price']), x['qty']) for x in t]} current={e.current_price} (expect 7.05 x20)")
print()
print("   mirror: resting bid 7.10 then aggressive SELL @7.05 -> must trade at 7.10")
e = new_engine()
A, B = new_account("1000000", 1000), new_account("1000000", 1000)
attach(e, [A, B])
e.add_limit_order("BUY", D("7.10"), 50, str(A.user_id))
t = e.add_limit_order("SELL", D("7.05"), 20, str(B.user_id))
print(f"  trades={[(str(x['price']), x['qty']) for x in t]} current={e.current_price} (expect 7.10 x20)")

print()
print("=" * 78)
print("F. fully-filled aggressor stays in engine.orders (never removed)")
print("=" * 78)
e = new_engine()
A = new_account("1000000", 1000)
B = new_account("1000000", 1000)
attach(e, [A, B])
e.add_limit_order("SELL", D("7.10"), 30, str(A.user_id))
t = e.add_limit_order("BUY", D("7.10"), 30, str(B.user_id))   # aggressor order id 000002
print(f"  trades={[(x['buy_id'], x['qty']) for x in t]}")
print(f"  engine.orders keys={list(e.orders.keys())} "
      f"quantities={[o.quantity for o in e.orders.values()]} "
      f"(aggressor 000002 fully filled but still tracked)")

print()
print("=" * 78)
print("G. get_orderbook best_bid uses dict insertion order, not sorted bid_prices")
print("=" * 78)
e = new_engine()
A, B = new_account("1000000", 1000), new_account("1000000", 1000)
attach(e, [A, B])
e.add_limit_order("BUY", D("7.00"), 10, str(A.user_id))   # inserted first
e.add_limit_order("BUY", D("7.10"), 10, str(B.user_id))   # inserted second, better price
ob = e.get_orderbook()
print(f"  bid_prices(sorted)={[str(x) for x in e.bid_prices]} "
      f"_get_top_bids={[(str(p), q) for p, q in e._get_top_bids()]}")
print(f"  get_orderbook best_bid={ob['best_bid']} best_ask={ob['best_ask']} "
      f"top_bids={[(str(p), q) for p, q in ob['top_bids']]} (best_bid should be 7.10)")

print()
print("=" * 78)
print("H. 6 bid levels, aggressive SELL sweeping all: top-5 truncation does not block")
print("=" * 78)
e = new_engine()
accts = [new_account("1000000", 1000) for _ in range(6)]
attach(e, accts)
for i, p in enumerate(["7.10", "7.05", "7.00", "6.95", "6.90", "6.85"]):
    e.add_limit_order("BUY", D(p), 10, str(accts[i].user_id))
print(f"  bid_prices after 6 inserts (top5 only)={[str(x) for x in e.bid_prices]} "
      f"bids_keys={[str(k) for k in e.bids.keys()]}")
t = e.add_limit_order("SELL", D("6.80"), 60, str(accts[0].user_id))
print(f"  traded_qty={sum(x['qty'] for x in t)} levels={[str(x['price']) for x in t]} "
      f"(expect 60 across 6 levels)")
show_book(e, "H")

print()
print("=" * 78)
print("H2. top-5 truncation: 6th level re-enters sorted heaps once better levels are gone")
print("=" * 78)
e = new_engine()
accts = [new_account("1000000", 1000) for _ in range(6)]
attach(e, accts)
prices = ["7.10", "7.05", "7.00", "6.95", "6.90", "6.85"]
ids = []
for i, p in enumerate(prices):
    t0 = len(e.trades)
    e.add_limit_order("BUY", D(p), 10, str(accts[i].user_id))
    ids.append(max(e.orders, key=lambda k: int(k)))
print(f"  bid_prices(top5)={[str(x) for x in e.bid_prices]} 6th={prices[-1]} excluded")
for oid in ids[:5]:
    e.cancel_order(oid)
print(f"  after cancelling top-5 orders: bid_prices={[str(x) for x in e.bid_prices]} "
      f"book qty={ {str(p): sum(o.quantity for o in d) for p, d in e.bids.items() if d} }")
t = e.add_limit_order("SELL", D("6.85"), 10, str(accts[0].user_id))
print(f"  aggressive SELL 10@6.85 -> trades={[(str(x['price']), x['qty']) for x in t]} "
      f"(6th level filled once it becomes best)")

print()
print("=" * 78)
print("J. realistic player order: BUY 1000 lots (100,000 sh) @7.30 against the")
print("   day-0 ask book measured by s05 (7.23x33000, 7.24x35400, 7.25x23100,")
print("   7.26x23700, 7.27x5300); correct: 100,000 trade, 0 rest")
print("=" * 78)
e = new_engine()
sellers = [new_account("0", 100000) for _ in range(5)]
buyer = new_account("1000000", 0)
attach(e, sellers + [buyer])
for s, p, q in [(sellers[0], "7.23", 33000), (sellers[1], "7.24", 35400),
                (sellers[2], "7.25", 23100), (sellers[3], "7.26", 23700),
                (sellers[4], "7.27", 5300)]:
    e.add_limit_order("SELL", D(p), q, str(s.user_id))
buyer.buy("600778", 1000, D("7.30"), e)
print(f"  trades={len(e.trades)} traded_qty={sum(t['qty'] for t in e.trades)} "
      f"(correct=100000; 100000-68400=31600 is lost)")
print(f"  buyer: cash={buyer.cash} freeze_cash={buyer.freeze_cash} untradable={buyer.untradable_stocks}")
print(f"  leaked={[(o.order_id, str(o.price), o.quantity) for o in leaked_orders(e)]}")
print(f"  asks left={ {str(p): sum(o.quantity for o in d) for p, d in e.asks.items() if d} }")
for a in sellers + [buyer]:
    a.settle_accounts()
e.settlement()
print(f"  after close: buyer freeze_cash={buyer.freeze_cash} (219->230680-style cash stays locked)")

print()
print("=" * 78)
print("I. cancel_order: resting sell cancelled, account stays frozen (no refund path)")
print("=" * 78)
e = new_engine()
A = new_account("1000000", 1000)
attach(e, [A])
A.sell("600778", 5, D("8.00"), e)     # 5 lots = 500 shares, no counterparty
print("  after sell (resting):", fmt(A))
oid = next(iter(e.orders))
print(f"  cancel_order({oid}) -> {e.cancel_order(oid)}")
print("  after cancel:        ", fmt(A), " book:",
      {str(p): sum(o.quantity for o in d) for p, d in e.asks.items() if d})
print("  => 500 shares still frozen, engine has no account hook in cancel_order")
print()
print("I2. cancel_order boundaries: two orders at one price, cancel one then the other")
e = new_engine()
A, B = new_account("1000000", 1000), new_account("1000000", 1000)
attach(e, [A, B])
e.add_limit_order("SELL", D("8.00"), 200, str(A.user_id))
e.add_limit_order("SELL", D("8.00"), 300, str(B.user_id))
print(f"  asks={[(o.order_id, o.quantity) for o in e.asks[D('8.00')]]} ask_prices={[str(x) for x in e.ask_prices]}")
print(f"  cancel first -> {e.cancel_order('000001')}; asks={[(o.order_id, o.quantity) for o in e.asks[D('8.00')]]}")
print(f"  cancel second -> {e.cancel_order('000002')}; asks_keys={[str(k) for k in e.asks.keys()]} "
      f"ask_prices={[str(x) for x in e.ask_prices]}")
print(f"  cancel missing 000999 -> {e.cancel_order('000999')}")
