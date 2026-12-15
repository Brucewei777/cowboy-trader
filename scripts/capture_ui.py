# -*- coding: utf-8 -*-
"""离屏 UI 冒烟测试 + 截图：菜单、面板、下单、委托/成交窗口、换日、存档。

用法（项目根目录）：
    .venv\\Scripts\\python.exe scripts\\capture_ui.py [输出png]
"""
from __future__ import annotations

import os
import sys
import traceback
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
os.chdir(SRC)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

app = QApplication([])
for name in ("warning", "critical", "information"):
    setattr(QMessageBox, name, staticmethod(lambda *a, **k: print(f"[QMessageBox.{name}] {a[1:]}")))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)

import MainUI  # noqa: E402


def main() -> int:
    out_png = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "ui_v19.png"
    window = MainUI.StockTraderUI()
    window.resize(1520, 1020)
    window.show()
    app.processEvents()

    print("== 启动 ==")
    print("窗口:", window.windowTitle(), "| 尺寸:", window.size().width(), "x", window.size().height())
    print("菜单:", [action.text() for action in window.menuBar().actions()])
    engine = window.market.engine
    print("账户数:", len(window.market.accounts), "| K线行数:", window.recent_kline.shape[0])
    print("价格:", window.price_label.text(), window.change_label.text(),
          "| 天数:", window.day_label.text())
    print("刷新耗时: %.1f ms" % window.refresh_cost_ms)

    # 未开始交易前不能下单
    cash_before = window.market.master_account.cash
    window.ticket.price_edit.setText(f"{float(engine.current_price):.2f}")
    window.ticket.amount_edit.setText("10")
    window._on_buy(float(engine.current_price), 10)
    print("\n== 未开始交易 ==")
    print("买入被拒:", window.message_label.text(),
          "| 反馈:", window.ticket.feedback_label.text(),
          "| 现金未变:", window.market.master_account.cash == cash_before,
          "| 买/卖按钮可用:", window.ticket.buy_button.isEnabled(), window.ticket.sell_button.isEnabled(),
          "| 菜单买入可用:", window.buy_action.isEnabled())
    window.ticket.buy_button.click()
    print("点击买入按钮后反馈:", window.ticket.feedback_label.text())

    # 开始交易并推进 60 个 tick，同时验证「每 10 个 tick 才形成一个固定点」
    window._toggle_trading()
    print("开始后买/卖按钮可用:", window.ticket.buy_button.isEnabled(),
          window.ticket.sell_button.isEnabled(), "| 菜单买入可用:", window.buy_action.isEnabled())
    for tick in range(1, 61):
        window.market.run_market()
        window._refresh_all()
        if tick in (9, 10, 19, 20):
            print(f"tick {tick}: 分时点数={len(window.intraday_chart._series)}"
                  f"（10 的倍数时才 +1）")
    print("\n== 推进 60 tick ==")
    print("价格:", window.price_label.text(), window.change_label.text(),
          "| 成交量(手):", window.stats.values["volume"].text(),
          "| 盘口档位:", len(engine.bids), "/", len(engine.asks))

    # 交易价格不随 tick 跳动
    window.ticket.price_edit.setText("7.11")
    for _ in range(10):
        window.market.run_market()
        window._refresh_all()
    print("价格框（手动填 7.11 后跑 10 tick）:", window.ticket.price_edit.text())

    # 涨跌停校验
    limit_up = float(engine.limit_up)
    limit_down = float(engine.limit_down)
    print(f"涨停 {limit_up:.2f} / 跌停 {limit_down:.2f}")
    cash_before = window.market.master_account.cash
    window.ticket.price_edit.setText(f"{limit_up + 0.5:.2f}")
    window.ticket.amount_edit.setText("1")
    window._on_buy(limit_up + 0.5, 1)
    print("超出涨停价下单：", window.message_label.text(),
          "| 冻结资金:", window.market.master_account.freeze_cash,
          "| 现金未变:", window.market.master_account.cash == cash_before)

    # 非法输入：点击买入按钮必须有持久反馈（不被下一 tick 刷新覆盖）
    window.ticket.price_edit.setText("")
    window.ticket.amount_edit.setText("")
    window.ticket.buy_button.click()
    print("空输入点击买入反馈:", window.ticket.feedback_label.text())
    window._refresh_all()
    print("刷新后反馈仍在:", window.ticket.feedback_label.text())

    # 资金不足
    window.ticket.price_edit.setText(f"{float(engine.current_price):.2f}")
    window.ticket.amount_edit.setText("9999999")
    window.ticket.buy_button.click()
    print("资金不足反馈:", window.ticket.feedback_label.text())

    # 低于现价的限价买单：应明确提示「已挂单」，而不是看起来没反应
    price = max(float(engine.limit_down), float(engine.current_price) - 0.30)
    window.ticket.price_edit.setText(f"{price:.2f}")
    window.ticket.amount_edit.setText("10")
    window.ticket.buy_button.click()
    print("挂单反馈:", window.ticket.feedback_label.text(), "|", window.message_label.text())
    window._show_orders_dialog()
    print("当前委托窗口行数:", window.orders_dialog.table.rowCount())
    window._cancel_all_orders()
    print("全部撤单后委托行数:", window.orders_dialog.table.rowCount())

    # 对手价买入（卖一 + 0.01）：立即成交
    ask = float(engine.best_ask_price() or engine.current_price)
    price = min(float(engine.limit_up), round(ask + 0.01, 2))
    window.ticket.price_edit.setText(f"{price:.2f}")
    window.ticket.amount_edit.setText("10")
    cash_before = window.market.master_account.cash
    window.ticket.buy_button.click()
    print("对手价买入反馈:", window.ticket.feedback_label.text(), "|", window.message_label.text())
    print(f"cash {cash_before} -> {window.market.master_account.cash}")

    # 成交窗口
    window._show_trades_dialog()
    print("成交窗口行数:", window.trades_dialog.table.rowCount())
    window.orders_dialog.close()
    window.trades_dialog.close()

    # 一天结束（现实 30 分钟/天）
    window.elapsed = timedelta(minutes=31)
    window._on_tick()
    print("\n== 换日 ==")
    print("天数:", window.day_label.text(), "| 新开盘价:", window.market.engine.open_price,
          "| 开始按钮:", window.start_button.text())

    # 存档 / 读取
    window._save_game()
    print("存档:", window.message_label.text())
    window._load_game()
    print("读档:", window.message_label.text(), "| 天数:", window.day_label.text())
    window._on_buy(float(window.market.engine.current_price), 10)
    print("读档后未开始交易买入:", window.message_label.text())

    # 读档后继续交易，并测试「把价格拉高后 AI 报价是否围绕新价位」
    window._toggle_trading()
    for _ in range(600):
        window.market.run_market()
        window._refresh_all()
    for _ in range(10):
        current_price = float(window.market.engine.current_price)
        target = min(float(window.market.engine.limit_up) - 0.01, current_price + 0.06)
        window._on_buy(round(target, 2), 800)
        for _ in range(12):
            window.market.run_market()
            window._refresh_all()
    engine = window.market.engine
    current_price = float(engine.current_price)
    asks = [float(p) for p in engine.ask_prices[:5]]
    bids = [float(p) for p in reversed(engine.bid_prices[-5:])]
    print("\n== 拉高价格后 ==")
    print(f"现价 {current_price:.2f} | 涨停 {engine.limit_up} / 跌停 {engine.limit_down}")
    print("卖盘:", [f"{p:.2f}" for p in asks], "| 买盘:", [f"{p:.2f}" for p in bids])
    if asks:
        print("卖盘对现价平均偏离: %.2f%%" % (sum(abs(p - current_price) / current_price * 100
                                                for p in asks) / len(asks)))
    if bids:
        print("买盘对现价平均偏离: %.2f%%" % (sum(abs(p - current_price) / current_price * 100
                                                for p in bids) / len(bids)))
    print("截图前刷新耗时: %.1f ms | 价格: %s" % (window.refresh_cost_ms, window.price_label.text()))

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
