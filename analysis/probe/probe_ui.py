# -*- coding: utf-8 -*-
"""离屏验证 GUI 能否启动、整条刷新链路是否跑通，以及几个 UI 层缺陷。"""
import os
import sys
import time
import traceback
from datetime import datetime, timedelta

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
BASE = r'C:\private\Work\Cowboy\src'
sys.path.insert(0, BASE)
os.chdir(BASE)

from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import QTimer

app = QApplication([])

# 拦截弹窗，避免离屏模式阻塞
for name in ['warning', 'critical', 'information']:
    def _mk(n):
        def _f(*a, **k):
            print('[QMessageBox.%s] %s' % (n, a[1:]))
        return _f
    setattr(QMessageBox, name, staticmethod(_mk(name)))


def sep(t):
    print('\n' + '=' * 72)
    print(t)
    print('=' * 72)


sep('1) 导入 MainUI（会 import mplfinance / backend_qt5agg / Market）')
try:
    import MainUI
    print('import OK')
except Exception:
    traceback.print_exc()
    sys.exit(1)

sep('2) 实例化窗口（含初始化 5 万账户、首次 refresh_data）')
t0 = time.time()
try:
    w = MainUI.StockTraderUI()
    w.show()
    print('实例化成功，耗时 %.1f 秒' % (time.time() - t0))
except Exception:
    traceback.print_exc()
    sys.exit(1)

print('窗口标题:', w.windowTitle())
print('K线行数:', w.recent_kline.shape[0], '列:', list(w.recent_kline.columns))
print('K线最后日期:', w.recent_kline.index[-1])
print('date_index =', w.market.date_index, ' time_span =', w.time_span, '天')
print('盘口 table 行数:', w.order_table.rowCount())
for r in range(10):
    print('  盘口行', r, [w.order_table.item(r, c).text() if w.order_table.item(r, c) else None for c in range(3)])
print('统计/资产标签:', {k: v.text() for k, v in w.stats_labels.items()})
print('资产标签:', {k: v.text() for k, v in w.port_info_labels.items()})

sep('3) 点“开始交易”并让定时器跑 3 秒')
try:
    w.on_start_market()
    print('on_start_market OK, start_btn enabled =', w.start_btn.isEnabled())
    print('engine.time_array =', w.market.engine.time_array)
    print('time_difference =', w.market.engine.time_difference)
except Exception:
    traceback.print_exc()

_loops = {'n': 0}


def _tick():
    _loops['n'] += 1
    if _loops['n'] >= 4:
        app.quit()


_t = QTimer()
_t.timeout.connect(_tick)
_t.start(800)
app.exec()
print('定时器回调 %d 次；成交笔数=%d 价格=%s' % (_loops['n'], len(w.market.engine.trades), w.market.engine.current_price))

sep('4) 手动买入（合法输入）')
try:
    w.price_edit.setText('7.06')
    w.amount_edit.setText('1')
    cash_before = w.market.master_account.cash
    w.on_buy()
    print('on_buy OK：master cash %s -> %s，持仓 %d，freeze_cash=%s'
          % (cash_before, w.market.master_account.cash,
             w.market.master_account.tradable_stocks + w.market.master_account.untradable_stocks,
             w.market.master_account.freeze_cash))
except Exception:
    traceback.print_exc()

sep('5) 手动买入（价格留空 —— 是否崩溃）')
try:
    w.price_edit.setText('')
    w.amount_edit.setText('1')
    w.on_buy()
    print('未崩溃')
except Exception as e:
    print('异常（UI 直接崩掉/未处理）:', type(e).__name__, e)

sep('6) 已有存档时重新加载（date_index >= 0 的续玩路径）')
try:
    w.market.date_index = 3
    w._initialize_data()
    print('续玩加载成功')
except Exception as e:
    print('续玩加载异常:', type(e).__name__, e)

sep('7) 模拟“一天结束”触发换日（把 start_time 提前 10 分钟）')
try:
    w.market.date_index = 0
    w.start_time = datetime.now() - timedelta(minutes=10)
    w.market.engine.initialize_data()
    before = w.market.date_index
    w.refresh_data()
    print('换日后 date_index %d -> %d，K线行数=%d，最后日期=%s，start_btn enabled=%s'
          % (before, w.market.date_index, w.recent_kline.shape[0], w.recent_kline.index[-1], w.start_btn.isEnabled()))
    w.refresh_data()   # 再刷一次，看是否继续自动跳日
    print('再刷新一次后 date_index =', w.market.date_index, '（start_time 未重置，会继续跳日）')
    print('追加行的值：')
    print(w.recent_kline.tail(1).to_string())
except Exception:
    traceback.print_exc()

sep('8) closeEvent 的保存逻辑（拦截 save_to_pickle，不写盘）')
try:
    saved = {}
    w.save_to_pickle = lambda data, filename='running_data.pkl': saved.update(shape=getattr(data, 'shape', None), fname=filename)
    from PySide6.QtGui import QCloseEvent
    w.market.engine.trades.append({'trade_id': 'x'})   # 让 trades 非空
    w.closeEvent(QCloseEvent())
    print('save_to_pickle 是否被调用:', saved)
    print('data.csv 是否被写入: 见上（若 trades 非空则 keys 非空 -> if not keys 为 False -> 不写 csv）')
except Exception:
    traceback.print_exc()

print('\n完成。')
