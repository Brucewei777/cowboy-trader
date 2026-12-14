# -*- coding: utf-8 -*-
"""UI 刷新性能 + 一天完整模拟的统计（价格/成交/换手/守恒）。"""
import os
import sys
import time
import statistics
from decimal import Decimal

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
BASE = r'C:\private\Work\Cowboy\src'
sys.path.insert(0, BASE)
os.chdir(BASE)

from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication([])
for name in ['warning', 'critical', 'information']:
    setattr(QMessageBox, name, staticmethod(lambda *a, **k: print('[QMessageBox]', a[1:])))

import MainUI

w = MainUI.StockTraderUI()
w.show()


def sep(t):
    print('\n' + '=' * 72)
    print(t)
    print('=' * 72)


def totals():
    money = Decimal('0')
    stock = 0
    neg = 0
    zero_share = 0
    for a in w.market.accounts.values():
        money += a.cash + a.freeze_cash
        stock += a.tradable_stocks + a.untradable_stocks + a.freeze_stock
        if a.cash < 0 or a.freeze_cash < 0 or a.tradable_stocks < 0 or a.freeze_stock < 0:
            neg += 1
        if a.tradable_stocks + a.untradable_stocks + a.freeze_stock == 0:
            zero_share += 1
    return money, stock, neg, zero_share


sep('A) 账户结构')
m0, s0, n0, z0 = totals()
print('账户总数=%d，0 持股账户=%d (%.1f%%)' % (len(w.market.accounts), z0, 100.0 * z0 / len(w.market.accounts)))
print('全市场货币=%s 股票=%s 股票市值@7.05=%s' % (f'{m0:,}', f'{s0:,}', f'{float(s0) * 7.05:,.0f}'))
print('num_investors=%d, 实际账户数=%d, Pareto 分配股本=%d 股'
      % (w.market.num_investors, len(w.market.accounts), w.market.total_shares * 100))

sep('B) refresh_data 单次耗时（10 次）')
w.start_time = None
times = []
for i in range(10):
    t = time.perf_counter()
    w.refresh_data()
    times.append((time.perf_counter() - t) * 1000)
print('单次耗时 ms: min=%.0f 中位=%.0f max=%.0f 平均=%.0f（UI 定时器间隔 800ms）'
      % (min(times), statistics.median(times), max(times), statistics.mean(times)))

sep('C) 按 UI 节奏跑满“一天”（time_span=2 分钟 -> 150 次 refresh）')
w.on_start_market()
w.start_time = None          # 避免换日，仅测一天内的行情
prices = []
t_start = time.perf_counter()
for i in range(150):
    prices.append(w.market.engine.current_price)
    w.refresh_data()
    if (i + 1) % 50 == 0:
        eng = w.market.engine
        print('  50tick: price=%s trades=%d vol=%s 买档=%d 卖档=%d'
              % (eng.current_price, len(eng.trades), eng.vol, len(eng.bids), len(eng.asks)))
elapsed = time.perf_counter() - t_start
eng = w.market.engine
print('150 次 refresh 实际耗时 %.1f 秒（真实 2 分钟一天的话定时器会堆积）' % elapsed)
print('价格: start=%s end=%s min=%s max=%s 变动次数=%d'
      % (prices[0], prices[-1], min(prices), max(prices),
         sum(1 for i in range(1, len(prices)) if prices[i] != prices[i - 1])))
print('成交笔数=%d 成交量=%d 股' % (len(eng.trades), eng.vol))
print('订单簿档位: 买 %d / 卖 %d；挂单总量 买=%d 股 卖=%d 股'
      % (len(eng.bids), len(eng.asks),
         sum(o.quantity for d in eng.bids.values() for o in d),
         sum(o.quantity for d in eng.asks.values() for o in d)))
print('当日换手率公式 vol/3.11e8 = %.6f%%' % (eng.vol / 3.11e8 * 100))
m1, s1, n1, z1 = totals()
print('一天后：货币 delta=%s 股票 delta=%d 负数账户=%d'
      % (f'{m1 - m0:,.2f}', s1 - s0, n1))
print('（股票 delta 为负 = 股票凭空消失；货币 delta 应为 0）')

sep('D) 收盘结算后再看')
try:
    w.market.close_market()
except Exception as e:
    print('close_market 异常:', type(e).__name__, e)
m2, s2, n2, z2 = totals()
print('收盘后：货币 delta=%s 股票 delta=%d；freeze_stock<0 账户数=%d；freeze_cash!=0 账户数=%d'
      % (f'{m2 - m0:,.2f}', s2 - s0,
         sum(1 for a in w.market.accounts.values() if a.freeze_stock < 0),
         sum(1 for a in w.market.accounts.values() if a.freeze_cash != 0)))
print('\n完成。')
