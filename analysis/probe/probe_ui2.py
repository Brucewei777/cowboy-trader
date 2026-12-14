# -*- coding: utf-8 -*-
"""验证：盘口/统计面板刷新条件、换日逻辑、30 天边界。"""
import os
import sys
import traceback
from datetime import datetime, timedelta

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
BASE = r'C:\private\Work\Cowboy\src'
sys.path.insert(0, BASE)
os.chdir(BASE)

from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication([])
for name in ['warning', 'critical', 'information']:
    def _mk(n):
        def _f(*a, **k):
            print('[QMessageBox.%s] %s' % (n, a[1:]))
        return _f
    setattr(QMessageBox, name, staticmethod(_mk(name)))

import MainUI

w = MainUI.StockTraderUI()
w.show()


def sep(t):
    print('\n' + '=' * 72)
    print(t)
    print('=' * 72)


sep('A) 空订单簿时，五档盘口/统计面板是否刷新')
print('初始 refresh 后 snapshot.empty =', w.market.engine.get_snapshot().empty)
print('统计标签:', {k: v.text() for k, v in w.stats_labels.items()})
print('资产标签:', {k: v.text() for k, v in w.port_info_labels.items()})

sep('B) 造出订单簿后再刷新，观察盘口/统计显示')
for _ in range(300):
    w.market.run_market()
    if not w.market.engine.get_snapshot().empty:
        break
print('book non-empty after %d run_market calls' % (_ + 1))
print('snapshot:\n', w.market.engine.get_snapshot().to_string())
w.refresh_data()
print('盘口表:')
for r in range(10):
    print('  行%d' % r, [w.order_table.item(r, c).text() if w.order_table.item(r, c) else None for c in range(3)])
print('统计标签:', {k: v.text() for k, v in w.stats_labels.items()})
print('（“开盘”“市盈率”始终是 --，代码从未赋值）')

sep('C) 换日逻辑：一天结束后 start_time 不重置会怎样')
w.market.date_index = 0
w.start_time = datetime.now() - timedelta(minutes=10)
w.market.engine.initialize_data()
print('换日前 date_index=%d K线行数=%d' % (w.market.date_index, w.recent_kline.shape[0]))
w.refresh_data()
print('第1次 refresh 后 date_index=%d K线行数=%d 最后日期=%s start_btn enabled=%s'
      % (w.market.date_index, w.recent_kline.shape[0], w.recent_kline.index[-1], w.start_btn.isEnabled()))
w.refresh_data()
print('第2次 refresh 后 date_index=%d K线行数=%d 最后日期=%s （start_time 未重置，继续自动跳日）'
      % (w.market.date_index, w.recent_kline.shape[0], w.recent_kline.index[-1]))
w.refresh_data()
print('第3次 refresh 后 date_index=%d' % w.market.date_index)

sep('D) 30 天边界（date_array 只有 30 项）')
w.market.date_index = 28
w.start_time = datetime.now() - timedelta(minutes=10)
for k in range(3):
    try:
        w.refresh_data()
        print('refresh#%d 后 date_index=%d' % (k + 1, w.market.date_index))
    except Exception:
        traceback.print_exc()

sep('E) 追加到 K 线的模拟日数据（单位/股票代码）')
print(w.recent_kline.tail(3).to_string())
print('注意：股票代码 %s，涨跌幅 %s（历史是百分数），Volume %s（历史是手）'
      % (w.recent_kline['股票代码'].iloc[-1],
         w.recent_kline['涨跌幅'].iloc[-1],
         w.recent_kline['Volume'].iloc[-1]))
print('\n完成。')
