# -*- coding: utf-8 -*-
"""离屏 UI 冒烟测试 + 截图：验证新核心下的旧 UI 能启动、刷新、下单、换日。

用法（在项目根目录）：
    .venv\\Scripts\\python.exe scripts\\capture_ui.py [输出png]
"""
from __future__ import annotations

import os
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
os.chdir(SRC)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])

for name in ("warning", "critical", "information"):
    def _mk(n):
        def _f(*a, **k):
            print(f"[QMessageBox.{n}] {a[1:]}")
        return _f
    setattr(QMessageBox, name, staticmethod(_mk(name)))

import MainUI  # noqa: E402


def main() -> int:
    out_png = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "ui_v2.png"
    window = MainUI.StockTraderUI()
    window.resize(1200, 900)
    window.show()

    print("== 启动 ==")
    print("K线行数:", window.recent_kline.shape[0], "| 最后日期:", window.recent_kline.index[-1])
    print("账户数:", len(window.market.accounts), "| 引擎:", type(window.market.engine).__name__)
    print("统计面板（开盘前）:", {k: v.text() for k, v in window.stats_labels.items()})

    # 点「开始交易」并人工推进 60 个 tick（相当于 60*800ms ≈ 48 秒）
    window.on_start_market()
    for _ in range(60):
        window.refresh_data()
    engine = window.market.engine
    print("\n== 推进 60 tick 后 ==")
    print(f"现价 {engine.current_price} | 开 {engine.open_price} | 高 {engine.high_price} | 低 {engine.low_price}")
    print(f"成交 {len(engine.trades)} 笔 / {engine.vol} 股")
    print("统计面板:", {k: v.text() for k, v in window.stats_labels.items()})
    print("资产面板:", {k: v.text() for k, v in window.port_info_labels.items()})
    print("盘口:")
    for row in range(10):
        print("  ", [window.order_table.item(row, c).text() if window.order_table.item(row, c) else None
                     for c in range(3)])
    print("分时点数:", len(engine.price_path))
    print("K线行数:", window.recent_kline.shape[0], "| 最后日期:", window.recent_kline.index[-1])
    print("K线最后一行:")
    print(window.recent_kline.tail(1).to_string())

    # 非法输入不再崩溃
    window.price_edit.setText("")
    window.amount_edit.setText("")
    window.on_buy()
    print("\n空输入 on_buy 未崩溃：OK")

    # 手动下单
    window.price_edit.setText(str(engine.current_price))
    window.amount_edit.setText("10")
    cash_before = window.market.master_account.cash
    window.on_buy()
    print(f"手动买入 10 手：cash {cash_before} -> {window.market.master_account.cash}, "
          f"freeze_cash={window.market.master_account.freeze_cash}")

    # 模拟一天结束：把开始时间提前，触发收盘/换日
    window.start_time = datetime.now() - timedelta(minutes=10)
    before_index = window.market.date_index
    window.refresh_data()
    print(f"\n换日：date_index {before_index} -> {window.market.date_index}，"
          f"新引擎开盘价 {window.market.engine.open_price}，start_btn enabled={window.start_btn.isEnabled()}")

    app.processEvents()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    ok = window.grab().save(str(out_png))
    print("\n截图:", ok, out_png)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        raise SystemExit(1)
