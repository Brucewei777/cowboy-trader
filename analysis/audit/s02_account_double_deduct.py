"""S02: passive-sell double deduction + portfolio-value / freeze accounting checks.

Scenario A: seller places a resting sell (sell() -> tradable -= q, freeze_stock += q),
then a buyer lifts it. _match_price_level does `passive_user.tradable_stocks -= qty`
again -> the same shares are removed from tradable twice.
Scenario B: same trade executed by an aggressive seller (control): correct.
Scenario C: get_portfolio_value ignores freeze_stock.
Scenario D: aggressive partial buy then passive fill of the remainder (consistency check).
"""
import sys
from decimal import Decimal

sys.path.insert(0, r"C:\private\Work\Cowboy\_audit")
from common import new_engine, new_account, attach, fmt, snap

D = Decimal


def line(tag, acc):
    s = snap(acc)
    print(f"  {tag:<34} cash={s['cash']} freeze_cash={s['freeze_cash']} "
          f"tradable={s['tradable']} untradable={s['untradable']} freeze_stock={s['freeze_stock']} "
          f"=> total_shares={s['total_shares']} total_money={s['total_money']}")


print("=" * 90)
print("A. resting sell 500 shares @8.00 then buyer lifts it in two fills (300 + 200)")
print("   seller starts with 1000 shares, so after selling 500 it must still have 500")
print("=" * 90)
e = new_engine()
A = new_account("1000000", 1000)     # seller
B1 = new_account("1000000000", 0)    # buyer 1
B2 = new_account("1000000000", 0)    # buyer 2
attach(e, [A, B1, B2])
A.sell("600778", 5, D("8.00"), e)    # 5 lots = 500 shares, no bid -> rests
line("A after placing resting sell", A)
print("  engine asks:", {str(p): sum(o.quantity for o in d) for p, d in e.asks.items() if d})

B1.buy("600778", 3, D("8.00"), e)    # 300 shares passive fill for A
line("A after passive fill 300", A)
print("  expected tradable=500 freeze=200 (A sold 300, 200 still on offer, total 700)")
print("  engine asks:", {str(p): sum(o.quantity for o in d) for p, d in e.asks.items() if d})

B2.buy("600778", 2, D("8.00"), e)    # 200 shares passive fill for A
line("A after passive fill 200", A)
print("  expected tradable=500 freeze=0  (A sold all 500, still owns 500)")
print("  ACTUAL  : tradable=0 freeze=0   -> 500 shares disappeared")
print("  A cash expected 1004000, actual", A.cash)
print("  engine asks:", {str(p): sum(o.quantity for o in d) for p, d in e.asks.items() if d})

print()
print("=" * 90)
print("B. control: same 500-share sale executed by an AGGRESSIVE seller")
print("   (the engine never touches the aggressor account; sell() does it once)")
print("=" * 90)
e = new_engine()
A2 = new_account("1000000", 1000)
B3 = new_account("1000000000", 0)
attach(e, [A2, B3])
B3.buy("600778", 5, D("8.00"), e)    # resting bid, 4000 frozen
line("B3 after resting buy", B3)
A2.sell("600778", 5, D("8.00"), e)   # aggressive sell hits B3's bid
line("A2 after aggressive sell 500", A2)
print("  expected/actual tradable=500 freeze=0 (correct path)")
line("B3 after being filled", B3)

print()
print("=" * 90)
print("C. get_portfolio_value ignores freeze_stock")
print("=" * 90)
e = new_engine()
A3 = new_account("1000000", 1000)
attach(e, [A3])
A3.sell("600778", 5, D("8.00"), e)
s = snap(A3)
print(f"  after resting sell 500 @8.00: tradable={s['tradable']} freeze_stock={s['freeze_stock']} cash={s['cash']}")
print(f"  get_portfolio_value(7.22)={A3.get_portfolio_value(D('7.22'))}")
print(f"  true value (incl. freeze_stock)={D('7.22') * (s['tradable'] + s['freeze_stock']) + s['cash']}")
print(f"  understatement={D('7.22') * s['freeze_stock']}")

print()
print("=" * 90)
print("D. aggressive partial buy (800 shares, only 500 available) then remainder filled later")
print("=" * 90)
e = new_engine()
S = new_account("1000000", 1000)
C = new_account("1000000", 0)
D2 = new_account("1000000", 1000)
attach(e, [S, C, D2])
S.sell("600778", 5, D("8.00"), e)    # 500 shares resting ask
C.buy("600778", 8, D("8.00"), e)     # 800 shares: 500 immediate, 300 rests
line("C after buy 800 (500 filled)", C)
print("  expected: cash=1000000-4000-2400=993600, freeze_cash=2400, untradable=500")
D2.sell("600778", 3, D("8.00"), e)   # 300 shares hits C's resting bid
line("C after passive fill 300", C)
print("  expected: cash=993600, freeze_cash=0, untradable=800")
C.settle_accounts()
line("C after settle_accounts", C)
print("  expected: tradable=800 (T+1 unlock)")
