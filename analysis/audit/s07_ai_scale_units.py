"""S07: AI account/order scale, unit conventions and trade_shares formula checks."""
import sys
from decimal import Decimal

sys.path.insert(0, r"C:\private\Work\Cowboy\_audit")
from common import SRC  # noqa: F401
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

app = QApplication([])

import random
import numpy as np

random.seed(20261214)
np.random.seed(20261214)

from Market import ShareMarket

D = Decimal
PRICE = D("7.22")

m = ShareMarket()
m.date_index = -1
m.build_market(PRICE)
accs = list(m.accounts.values())
ai = [m.accounts[k] for k in m.ai_accounts_keys]

cash_total = sum((a.cash for a in ai), D(0))
shares_total = sum(a.tradable_stocks for a in ai)
master = m.master_account
print("=" * 100)
print("A. account generation")
print("=" * 100)
print(f"  accounts in dict={len(m.accounts)}  AI list={len(ai)}  num_investors={m.num_investors} "
      f"  generate_account(amount) loop range(1,amount) -> {len(accs)-1} AI accounts")
print(f"  accounts with initial shares>0: {sum(1 for a in ai if a.stocks > 0)}; "
      f"accounts with 0 shares: {sum(1 for a in ai if a.stocks == 0)}")
print(f"  AI shares={shares_total} (target total_shares*100 = {m.total_shares * 100}); "
      f"missing={m.total_shares*100 - shares_total}")
print(f"  master: cash={master.cash} shares={master.tradable_stocks} "
      f"({master.tradable_stocks / (shares_total + master.tradable_stocks):.1%} of all shares)")
print(f"  AI cash total={cash_total} ; avg={cash_total/len(ai):.2f} ; top-3={[str(x) for x in sorted((a.cash for a in ai), reverse=True)[:3]]}")
print(f"  AI float market cap at 7.22={PRICE*shares_total}")
print(f"  cash / AI float market cap = {float(cash_total/(PRICE*shares_total)):.1f}x")
print(f"  avg shares per share-holding account="
      f"{shares_total / max(1, sum(1 for a in ai if a.stocks > 0)):.1f}")

print()
print("  cash level formula: base_cash = level*15, real_cash=base+noise, *10000")
for level in (1500, 750, 300, 75, 30, 5):
    print(f"    level {level:5d}: level*15={level*15:6d} -> *10000 = {D(level*15*10000)}, "
          f"comment/intended '{level}万' would be {D(level*10000)}")
print(f"  weighted mean level={sum(p*v for p, v in zip(m.percent, m.volume)):.3f} "
      f"-> mean cash={D(str(sum(p*v for p, v in zip(m.percent, m.volume)) * 15 * 10000))}")

print()
print("=" * 100)
print("B. per-order size implied by trade_shares()")
print("=" * 100)
print("  BUY : invest = floor(cash * risk / 500 / deal_price)   [unit: lots]")
print("        buy() multiplies by 100 -> shares; cost/cash = risk/5 (20%..100%)")
print("  SELL: invest = int(tradable * risk / 500)              [unit: lots]")
print("        sell() multiplies by 100 -> shares = tradable*risk/5")
avg_cash = cash_total / len(ai)
for risk in range(1, 6):
    lots = int(avg_cash * risk / 500 / PRICE)
    shares = lots * 100
    cost = shares * PRICE
    print(f"    risk={risk}: avg cash {avg_cash:.0f} -> {lots} lots = {shares} shares, "
          f"cost={cost:.0f} = {cost/avg_cash:.1%} of cash")
top_cash = max(a.cash for a in ai)
lots_top = int(top_cash * 5 / 500 / PRICE)
print(f"  richest account cash={top_cash}, risk=5 -> {lots_top} lots = {lots_top*100} shares, "
      f"cost={D(lots_top*100)*PRICE}, = {float(D(lots_top*100)*PRICE/top_cash):.1%} of cash, "
      f"{lots_top*100/shares_total:.2%} of AI float")
avg_sh = shares_total // max(1, sum(1 for a in ai if a.stocks > 0))
print(f"  avg holding {avg_sh} shares; sell risk=1 -> {int(avg_sh*1/500)} lots = "
      f"{int(avg_sh*1/500)*100} shares = {int(avg_sh*1/500)*100/avg_sh:.1%} of holding")
print("  intended reading of the formula (cash*risk/500 yuan, then /price = shares) would be")
print(f"    risk=1 avg: {avg_cash*1/500:.0f} yuan / {PRICE} = {int(avg_cash/500/PRICE)} shares "
      f"(the code then multiplies that by 100 again -> 100x oversizing)")

print()
print("=" * 100)
print("C. wealth/risk tier distribution")
print("=" * 100)
tiers = {"1500(>=1000万)": 0, "750(>=500万)": 0, "300(>=100万)": 0, "75(<100万)": 0}
risk = {i: 0 for i in range(1, 6)}
for a in ai:
    v = a.get_portfolio_value(PRICE)
    if v >= 10000000:
        tiers["1500(>=1000万)"] += 1
    elif v >= 5000000:
        tiers["750(>=500万)"] += 1
    elif v >= 1000000:
        tiers["300(>=100万)"] += 1
    else:
        tiers["75(<100万)"] += 1
    risk[a.risk_preference] += 1
print(f"  TradingModel.calculate_confidence tiers: {tiers}")
print(f"  cal_risk_prefer risk distribution: {risk}")
min_v = min(a.get_portfolio_value(PRICE) for a in ai)
min_cash = min(a.cash for a in ai)
print(f"  min account value={min_v}, min cash={min_cash} -> every account is > 500,000,")
print(f"  so cal_risk_prefer always takes the >500k branch; the weights branch (risk 4/5,")
print(f"  47% chance of risk=5) is dead code. Aggressive AI never exists.")

print()
print("=" * 100)
print("D. unit / display checks")
print("=" * 100)
vol = 37300
turn = D(vol) / D("3.11") / 10000 / 10000
print(f"  turnover formula vol/3.11/1e8 with vol={vol}: {turn} "
      f"(implies float {D('3.11')*100000000} shares; actual AI float {shares_total})")
print(f"  implied float / actual float = {D('3.11')*100000000/shares_total:.2f}x; "
      f"reported turnover understated by that factor")
print(f"  MainUI formats it with :.2f -> '{turn:.2f}' (a fraction formatted as if percent)")
chg = (D("7.29") - D("7.22")) / D("7.22")
print(f"  price change fraction {chg} -> MainUI :.2f -> '{chg:.2f}' (should be 0.97%)")
print(f"  振幅 is hard-coded Decimal('0.0') in get_intra_day_price")
print(f"  成交量 engine vol={vol} shares vs original_data Volume=254709 (手, 100 shares) "
      f"-> unit mismatch in the stats panel")

print()
print("=" * 100)
print("E. trade_shares() price formulas")
print("=" * 100)
close = D("7.22")
cur = D("6.64")   # -8.03% from close
expr = cur - close / close
print(f"  BUY branch test: current={cur}, close={close}")
print(f"    `(current - close/close) < -0.07` = {expr} < -0.07 = {expr < D('-0.07')}  (never true)")
print(f"    intended `(current-close)/close < -0.07` = {(cur-close)/close < D('-0.07')}")
change_limit = (close / 10).quantize(D("0.01"))
print(f"  change_limit=(close/10)={change_limit} (10% limit, OK)")
print(f"  BUY limit = current - delta, delta in 0..0.05 -> never above current")
print(f"  SELL limit = current + delta -> never below current; both non-marketable unless delta=0")
