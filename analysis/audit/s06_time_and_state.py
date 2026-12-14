"""S06: intraday time axis and engine state across a day rollover (item 6).

Reproduces:
  * engine without initialize_data() (exactly what ShareMarket.build_market creates):
    get_intra_day_price() returns a single constant timestamp 2026-01-11 09:30.
  * eager-append logic: duplicate calls in one minute overwrite, skipped minutes
    leave holes, no resampling/back-fill.
  * settlement() clears intraday_kline but keeps trades/orders/time_array;
    build_market() replaces the engine object -> old day's state unreachable.
  * MainUI.closeEvent's CSV branch is inverted; new engine has empty trades.
"""
import sys
from datetime import datetime
from decimal import Decimal

sys.path.insert(0, r"C:\private\Work\Cowboy\_audit")
from common import new_engine, new_account, attach

import pandas as pd

D = Decimal


def show_df(tag, engine):
    df = engine.get_intra_day_price()
    print(f"  {tag}: rows={len(df)} time_array={[str(x) for x in engine.time_array]} "
          f"keys={[str(k) for k in engine.price_dict.keys()]} df_days={[str(x) for x in df['day']]}")
    return df


print("=" * 96)
print("A. fresh engine, time_difference is None (this is what build_market() creates)")
print("=" * 96)
e = new_engine("7.22")
print(f"  time_difference={e.time_difference} time_span={e.time_span}")
e.current_price = D("7.25")
show_df("call 1 (price 7.25)", e)
e.current_price = D("7.30")
show_df("call 2 (price 7.30)", e)
e.current_price = D("7.35")
df = show_df("call 3 (price 7.35)", e)
print("  -> one row only, always 2026-01-11 09:30:00; the minute price is overwritten.")
today = pd.Timestamp.now().normalize()
print(f"  MainUI filter today={today.date()}: rows kept="
      f"{len(df[df['day'].dt.date == today.date()])} (chart would be empty)")

print()
print("=" * 96)
print("B. engine.initialize_data(): virtual clock starts at 09:30")
print("=" * 96)
e2 = new_engine("7.22")
e2.initialize_data()
print(f"  time_difference={e2.time_difference} initial time_array={[str(x) for x in e2.time_array]}")
e2.current_price = D("7.21")
show_df("immediately (same real minute)", e2)
e2.current_price = D("7.20")
show_df("again within the same minute", e2)
# move the virtual clock forward by 1 and then by 3 minutes (skip 09:32)
e2.time_difference = e2.time_difference + pd.Timedelta(minutes=1)
show_df("virtual +1 minute", e2)
e2.time_difference = e2.time_difference + pd.Timedelta(minutes=2)
show_df("virtual +3 minutes (09:32 skipped)", e2)
print("  -> 09:32 is missing; nothing resamples/back-fills. A slow/stalled tick")
print("     leaves a hole in the intraday line, and repeated calls overwrite the")
print("     current minute's price instead of adding a point.")

print()
print("=" * 96)
print("C. settlement() state + build_market() replacement")
print("=" * 96)
e3 = new_engine("7.22")
A = new_account("1000000", 1000)
B = new_account("1000000", 0)
attach(e3, [A, B])
A.sell("600778", 5, D("8.00"), e3)     # resting ask
B.buy("600778", 3, D("8.00"), e3)      # 300 shares trade, 200 shares remain resting
e3.current_price = D("7.30")
e3.get_intra_day_price()
print(f"  before settlement: trades={len(e3.trades)} orders={len(e3.orders)} "
      f"book_asks={sum(len(d) for d in e3.asks.values())} intraday_rows={len(e3.intraday_kline)} "
      f"time_array_len={len(e3.time_array)}")
e3.settlement()
print(f"  after settlement : trades={len(e3.trades)} orders={len(e3.orders)} "
      f"book_asks={sum(len(d) for d in e3.asks.values())} intraday_kline={e3.intraday_kline} "
      f"time_array_len={len(e3.time_array)} close_price={e3.close_price}")
print("  -> only the book is cleared; trades/orders/time_array survive on the old object.")

# simulate ShareMarket.build_market(): replace engine, keep accounts
from Market import ShareMarket
m = ShareMarket()
m.accounts = {str(A.user_id): A}
m.date_index = 0
old = m.engine = e3
m.build_market(D("7.30"))
print(f"  after build_market: new engine is old? {m.engine is old}; "
      f"new trades={len(m.engine.trades)} new orders={len(m.engine.orders)} "
      f"new_time_difference={m.engine.time_difference} new_time_array={m.engine.time_array}")
print(f"  old engine still holds trades={len(old.trades)} orders={len(old.orders)} "
      f"but is unreachable from the market")

print()
print("=" * 96)
print("D. MainUI.closeEvent CSV branch")
print("=" * 96)
try:
    keys = m.engine.trades[0].keys()
    print(f"  new engine trades[0] -> {keys}")
except Exception as ex:
    print(f"  new engine trades[0] raises {type(ex).__name__}: {ex}")
print("  non-empty case: keys is dict_keys([...]); `if not keys:` is False -> writer never runs")
print("  empty case    : trades[0] raises IndexError -> caught by except, prints 保存失败")
print("  => data.csv is never written by the shipped closeEvent")

print()
print("=" * 96)
print("E. initialize_data() does not clear the order book")
print("=" * 96)
e4 = new_engine("7.22")
A4 = new_account("1000000", 1000)
attach(e4, [A4])
A4.sell("600778", 5, D("8.00"), e4)
print(f"  before initialize_data: asks={sum(len(d) for d in e4.asks.values())} "
      f"orders={len(e4.orders)} current={e4.current_price}")
e4.initialize_data()
print(f"  after  initialize_data: asks={sum(len(d) for d in e4.asks.values())} "
      f"orders={len(e4.orders)} current={e4.current_price} "
      f"(pre-start resting orders survive a 'new session' reset)")

print()
print("=" * 96)
print("F. time_span other than 2 breaks the intraday series")
print("=" * 96)
for span in (3, 30, 60):
    e5 = new_engine("7.22")
    e5.time_span = span
    try:
        e5.initialize_data()
        df = e5.get_intra_day_price()
        print(f"  time_span={span}: ok, rows={len(df)}")
    except Exception as ex:
        print(f"  time_span={span}: {type(ex).__name__}: {ex}")
print("  time_span=2 (the hard-coded engine value) is the only value that works:")
print("    _init_intraday_time_array pre-seeds time_span-1 future minutes;")
print("    get_intra_day_price builds DataFrame(day=time_array, close=price_dict.values())")
print("    with different lengths -> ValueError for span>=3; span>=31 also overflows minutes.")

