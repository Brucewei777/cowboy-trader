"""S03: close-of-day ordering + settlement coverage (items 3 and 6, part 1).

Part 1: replicate ShareMarket.close_market(): settle_accounts() for all accounts
        FIRST, then engine.settlement(). Compare with the reversed (correct) order.
Part 2: leaked aggressive BUY order (item 1): its frozen cash is never returned.
Part 3: leaked aggressive SELL order: frozen shares are rescued by settle_accounts
        only because the order is NOT in the book (asymmetry).
"""
import sys
from decimal import Decimal

sys.path.insert(0, r"C:\private\Work\Cowboy\_audit")
from common import new_engine, new_account, attach, fmt, snap, leaked_orders

D = Decimal


def close_market_like_project(engine, accounts):
    for a in accounts:
        a.settle_accounts()
    engine.settlement()


def close_market_correct_order(engine, accounts):
    engine.settlement()
    for a in accounts:
        a.settle_accounts()


def line(tag, acc):
    s = snap(acc)
    print(f"  {tag:<42} cash={s['cash']} freeze_cash={s['freeze_cash']} "
          f"tradable={s['tradable']} untradable={s['untradable']} freeze_stock={s['freeze_stock']} "
          f"=> total_shares={s['total_shares']} total_money={s['total_money']}")


print("=" * 96)
print("P1. resting sell 500@8.00 by A + resting buy 500@7.90 by B, then close_market()")
print("=" * 96)
e = new_engine()
A = new_account("1000000", 1000)
B = new_account("1000000", 0)
attach(e, [A, B])
A.sell("600778", 5, D("8.00"), e)   # resting ask 500
B.buy("600778", 5, D("7.90"), e)    # resting bid 500 (3950 frozen)
line("A pre-close", A)
line("B pre-close", B)
print(f"  book: asks={ {str(p): sum(o.quantity for o in d) for p,d in e.asks.items() if d} } "
      f"bids={ {str(p): sum(o.quantity for o in d) for p,d in e.bids.items() if d} }")

close_market_like_project(e, [A, B])
line("A after settle_accounts->settlement", A)
line("B after settle_accounts->settlement", B)
print("  A should be tradable=1000 freeze_stock=0 (sell order cancelled at close).")
print("  ACTUAL: tradable=1500, freeze_stock=-500 -> +500 tradable and negative freeze.")
ok = A.sell("600778", 15, D("8.00"), e)   # 15 lots = 1500 shares, true holding is 1000
print(f"  oversell check: A.sell(1500 shares) while true holding is 1000 -> returned {ok}; "
      f"tradable={A.tradable_stocks} freeze_stock={A.freeze_stock}")
print("  => the inflated tradable passes sell()'s only guard (tradable >= quantity).")
A.settle_accounts()
line("A after next-day settle_accounts again", A)
print("  negative freeze is folded back next close (temporary +500 tradable window).")

# identical setup, correct order
e2 = new_engine()
A2 = new_account("1000000", 1000)
B2 = new_account("1000000", 0)
attach(e2, [A2, B2])
A2.sell("600778", 5, D("8.00"), e2)
B2.buy("600778", 5, D("7.90"), e2)
close_market_correct_order(e2, [A2, B2])
line("A with settlement()->settle_accounts", A2)
line("B with settlement()->settle_accounts", B2)
print("  correct order gives tradable=1000, freeze_stock=0, cash refunded.")

print()
print("=" * 96)
print("P2. leaked aggressive BUY: 100 shares @7.30 against 30@7.10 + 30@7.05 + 30@7.00")
print("    engine fills 70, loses 30 (not in book). buy() froze 30*7.30 = 219.")
print("=" * 96)
e = new_engine()
S1, S2, S3 = new_account("0", 1000), new_account("0", 1000), new_account("0", 1000)
B = new_account("1000000", 0)
attach(e, [S1, S2, S3, B])
for s, p in [(S1, "7.10"), (S2, "7.05"), (S3, "7.00")]:
    e.add_limit_order("SELL", D(p), 30, str(s.user_id))
B.buy("600778", 1, D("7.30"), e)    # 1 lot = 100 shares
line("B after aggressive buy 100", B)
print(f"  leaked orders: {[(o.order_id, str(o.price), o.quantity) for o in leaked_orders(e)]}")
print(f"  engine bids={ {str(p): sum(o.quantity for o in d) for p,d in e.bids.items() if d} } "
      f"asks={ {str(p): sum(o.quantity for o in d) for p,d in e.asks.items() if d} }")
# close twice, as the UI would on two consecutive days
close_market_like_project(e, [S1, S2, S3, B])
line("B after close #1", B)
close_market_like_project(e, [S1, S2, S3, B])
line("B after close #2", B)
print("  freeze_cash=219 survives every settlement: no order in bids -> never refunded.")

print()
print("=" * 96)
print("P3. leaked aggressive SELL: 100 shares @6.90 against 30@7.10 + 30@7.05 + 30@7.00")
print("    engine sells 70, loses 30 (not in book). sell() froze 30 shares.")
print("=" * 96)
e = new_engine()
A = new_account("1000000", 1000)
b1, b2, b3 = new_account("1000000", 0), new_account("1000000", 0), new_account("1000000", 0)
attach(e, [A, b1, b2, b3])
for b, p in [(b1, "7.10"), (b2, "7.05"), (b3, "7.00")]:
    e.add_limit_order("BUY", D(p), 30, str(b.user_id))
A.sell("600778", 1, D("6.90"), e)    # 100 shares
line("A after aggressive sell 100", A)
print(f"  leaked orders: {[(o.order_id, str(o.price), o.quantity) for o in leaked_orders(e)]}")
close_market_like_project(e, [A, b1, b2, b3])
line("A after close #1", A)
print("  A owns 1000-70=930 -> settle_accounts folds the 30 frozen shares, so the")
print("  leaked sell residual is accidentally released (unlike the leaked buy cash).")
