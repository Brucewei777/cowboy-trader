# -*- coding: utf-8 -*-
"""离屏截一张当前 UI 的图，便于人工核对界面效果。"""
import os
import sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
BASE = r'C:\private\Work\Cowboy\src'
sys.path.insert(0, BASE)
os.chdir(BASE)

from PySide6.QtWidgets import QApplication, QMessageBox

app = QApplication([])
for name in ['warning', 'critical', 'information']:
    setattr(QMessageBox, name, staticmethod(lambda *a, **k: None))

import MainUI

w = MainUI.StockTraderUI()
w.resize(1200, 900)
w.show()
# 让订单簿有内容
for _ in range(400):
    w.market.run_market()
    if not w.market.engine.get_snapshot().empty and len(w.market.engine.bids) >= 3:
        break
w.refresh_data()
app.processEvents()
out = r'C:\private\Work\Cowboy\_probe\ui_current.png'
ok = w.grab().save(out)
print('saved:', ok, out, os.path.getsize(out) if os.path.exists(out) else None)
