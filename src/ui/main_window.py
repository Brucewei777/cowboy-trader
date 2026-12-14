# -*- coding: utf-8 -*-
"""COWBOY 操盘手 · 专业交易终端界面（V2 UI）。

布局：
    顶部工具栏：标的 / 最新价 / 涨跌 / 大盘 / 天数 / 进度 / 开始-暂停 / 保存 / 读取
    左侧：分时图（个股 + 大盘归一）、日 K 线（蜡烛 + 成交量 + MA5/MA10）
    右侧：大盘指数、五档盘口、盘口统计、资产、下单、委托/成交/持仓（页签）
    底部：状态提示 / 情绪 / 消息 / 刷新延迟
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pandas as pd
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QMessageBox, QPushButton,
                               QScrollArea, QSizePolicy, QSplitter,
                               QStatusBar, QTabWidget, QVBoxLayout, QWidget)

from config import MarketConfig
from Market import ShareMarket

from . import theme
from .charts import IntradayChart, KLineChart
from .widgets import (Card, IndexPanel, OrderBookWidget, OrdersPanel,
                      PortfolioPanel, PositionsPanel, StatPair, TradeTicket,
                      TradesPanel, color_for, fmt_money, fmt_qty)

HISTORY_COLUMNS = {"开盘": "Open", "收盘": "Close", "最高": "High",
                   "最低": "Low", "成交量": "Volume"}


class StockTraderUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("COWBOY · 操盘手 V2")
        self.resize(1520, 1020)
        self.setMinimumSize(1180, 820)
        app = QApplication.instance()
        if app is not None:
            theme.apply_theme(app)

        self.config = MarketConfig()
        self.market = ShareMarket(self.config)
        self.recent_kline: pd.DataFrame | None = None

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._on_tick)
        self.running = False
        self.start_time: datetime | None = None
        self.elapsed = timedelta(0)
        self.day_start_equity = Decimal("0")
        self.initial_equity = (self.config.master_cash
                               + self.config.master_stocks * self.config.open_price)
        self.refresh_cost_ms = 0.0
        self._message = "就绪"

        self._new_game()
        self._build_ui()
        self._refresh_all()

    # ------------------------------------------------------------------ 初始化
    def _history_path(self) -> Path:
        for base in (Path.cwd(), Path(__file__).resolve().parent.parent):
            path = base / self.config.history_file
            if path.exists():
                return path
        raise FileNotFoundError(self.config.history_file)

    def _load_history(self) -> pd.DataFrame:
        df = pd.read_pickle(self._history_path())
        df = df.rename(columns=HISTORY_COLUMNS)
        df.index = pd.to_datetime(df.index)
        for column in ("Open", "Close", "High", "Low", "Volume"):
            if column not in df.columns:
                df[column] = 0.0
        return df

    def _new_game(self) -> None:
        self.recent_kline = self._load_history()
        self.market = ShareMarket(self.config)
        self.market.build_market()
        self.market.date_index = 0
        self._sync_kline_row()
        self.day_start_equity = self._equity()

    def _resume_game(self) -> bool:
        if not self.market.load():
            return False
        index_level = self.market.index.level
        self.market.build_market(self.market.last_close)
        self.market.index.level = index_level
        self.recent_kline = self._load_history()
        self.day_start_equity = self._equity()
        return True

    # ------------------------------------------------------------------ 界面
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_topbar())

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(4)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_charts())
        splitter.addWidget(self._build_side())
        splitter.setSizes([1120, 388])
        outer.addWidget(splitter, 1)

        self.setStatusBar(self._build_statusbar())

        QShortcut(QKeySequence("Space"), self).activated.connect(self._toggle_trading)
        QShortcut(QKeySequence("F1"), self).activated.connect(self._buy_from_ticket)
        QShortcut(QKeySequence("F2"), self).activated.connect(self._sell_from_ticket)
        QShortcut(QKeySequence("F5"), self).activated.connect(self._save_game)

    def _build_topbar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("topbar")
        bar.setFixedHeight(60)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(12)

        brand = QLabel("COWBOY 操盘手")
        brand.setObjectName("brand")
        layout.addWidget(brand)

        self.symbol_label = QLabel(self.config.symbol)
        self.symbol_label.setObjectName("symbol")
        layout.addWidget(self.symbol_label)

        self.price_label = QLabel("--")
        self.price_label.setObjectName("bigPrice")
        layout.addWidget(self.price_label)

        self.change_label = QLabel("--")
        self.change_label.setObjectName("change")
        layout.addWidget(self.change_label)

        layout.addSpacing(8)
        self.index_label = QLabel("大盘 --")
        self.index_label.setObjectName("dim")
        layout.addWidget(self.index_label)
        layout.addStretch(1)

        self.day_label = QLabel("第 1/30 天 · 0%")
        self.day_label.setObjectName("dim")
        layout.addWidget(self.day_label)

        self.start_button = QPushButton("开始交易")
        self.start_button.setObjectName("primaryButton")
        self.start_button.clicked.connect(self._toggle_trading)
        layout.addWidget(self.start_button)

        self.save_button = QPushButton("保存")
        self.save_button.clicked.connect(self._save_game)
        layout.addWidget(self.save_button)

        self.load_button = QPushButton("读取")
        self.load_button.clicked.connect(self._load_game)
        layout.addWidget(self.load_button)
        return bar

    def _build_charts(self) -> QWidget:
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(8, 8, 4, 8)
        layout.setSpacing(8)

        self.intraday_chart = IntradayChart()
        intraday_card = Card("")
        intraday_card.add_row(self.intraday_chart, 1)
        layout.addWidget(intraday_card, 4)

        self.kline_chart = KLineChart()
        kline_card = Card("")
        kline_card.add_row(self.kline_chart, 1)
        layout.addWidget(kline_card, 6)
        return wrapper

    def _build_side(self) -> QWidget:
        panel = QWidget()
        panel.setMinimumWidth(0)
        panel.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(4, 8, 8, 8)
        layout.setSpacing(6)

        self.index_panel = IndexPanel()
        layout.addWidget(self.index_panel)

        book_card = Card("五档盘口")
        self.order_book = OrderBookWidget()
        book_card.add_row(self.order_book, 1)
        layout.addWidget(book_card, 1)

        stats_card = Card("盘口统计")
        self.stats = StatPair([
            ("今开", "open"), ("最高", "high"), ("最低", "low"), ("昨收", "prev"),
            ("涨跌", "change"), ("振幅", "amplitude"), ("成交量(手)", "volume"),
            ("换手率", "turnover"),
        ], columns=3)
        stats_card.add_row(self.stats)
        layout.addWidget(stats_card)

        self.portfolio = PortfolioPanel()
        layout.addWidget(self.portfolio)

        self.ticket = TradeTicket()
        self.ticket.buy_clicked.connect(self._on_buy)
        self.ticket.sell_clicked.connect(self._on_sell)
        layout.addWidget(self.ticket)

        tabs = QTabWidget()
        self.orders_panel = OrdersPanel("")
        self.trades_panel = TradesPanel("")
        self.positions_panel = PositionsPanel("")
        self.orders_panel.cancel_requested.connect(self._on_cancel_order)
        tabs.addTab(self.orders_panel, "委托")
        tabs.addTab(self.trades_panel, "成交")
        tabs.addTab(self.positions_panel, "持仓")
        tabs.setFixedHeight(140)
        layout.addWidget(tabs)
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedWidth(388)
        scroll.setWidget(panel)
        return scroll

    def _build_statusbar(self) -> QStatusBar:
        bar = QStatusBar()
        self.message_label = QLabel("就绪")
        self.sentiment_label = QLabel("情绪 0.00")
        self.news_label = QLabel("消息 -")
        self.latency_label = QLabel("--")
        bar.addWidget(self.message_label, 1)
        bar.addPermanentWidget(self.sentiment_label)
        bar.addPermanentWidget(self.news_label)
        bar.addPermanentWidget(self.latency_label)
        return bar

    # ------------------------------------------------------------------ 数据刷新
    def _equity(self) -> Decimal:
        engine = self.market.engine
        price = engine.current_price if engine else self.config.open_price
        return self.market.master_account.get_portfolio_value(price)

    def _sync_kline_row(self) -> None:
        if self.recent_kline is None or self.market.engine is None:
            return
        engine = self.market.engine
        kline = engine.intraday_kline or {}
        if not kline:
            return
        day = self.market.date_array[min(self.market.date_index,
                                         len(self.market.date_array) - 1)]
        midnight = datetime.strptime(day, "%Y-%m-%d")
        row = {
            "股票代码": self.config.symbol,
            "Open": float(kline.get("Open", 0)),
            "Close": float(kline.get("Close", 0)),
            "High": float(kline.get("High", 0)),
            "Low": float(kline.get("Low", 0)),
            "Volume": float(kline.get("Volume", 0)),
            "成交额": float(kline.get("成交额", 0)),
            "振幅": float(kline.get("振幅", 0)),
            "涨跌幅": float(kline.get("涨跌幅", 0)),
            "涨跌额": float(kline.get("涨跌额", 0)),
            "换手率": float(kline.get("换手率", 0)),
        }
        if midnight in self.recent_kline.index:
            for key, value in row.items():
                self.recent_kline.loc[midnight, key] = value
        else:
            self.recent_kline = pd.concat(
                [self.recent_kline, pd.DataFrame([row], index=[midnight])])

    def _refresh_all(self) -> None:
        started = time.perf_counter()
        engine = self.market.engine
        if engine is None:
            return
        self._sync_kline_row()
        self._update_topbar()
        self._update_charts()
        self._update_side(engine)
        self._update_tables(engine)
        self._update_status()
        self.refresh_cost_ms = (time.perf_counter() - started) * 1000

    def _update_topbar(self) -> None:
        engine = self.market.engine
        prev_close = float(engine.close_price or engine.open_price)
        price = float(engine.current_price)
        change = price - prev_close
        pct = change / prev_close * 100 if prev_close else 0.0
        color = color_for(change)
        self.price_label.setText(f"{price:.2f}")
        self.price_label.setStyleSheet(f"color: {color};")
        self.change_label.setText(f"{change:+.2f}  {pct:+.2f}%")
        self.change_label.setStyleSheet(f"color: {color};")
        snapshot = self.market.index.snapshot()
        self.index_label.setText(
            f"大盘 {snapshot['level']:.2f}  {snapshot['change_pct']:+.2f}%")
        self.index_label.setStyleSheet(
            f"color: {color_for(snapshot['change_pct'])};")
        total_days = len(self.market.date_array) or 1
        progress = int(self._day_progress() * 100)
        self.day_label.setText(
            f"第 {min(self.market.date_index + 1, total_days)}/{total_days} 天 · {progress}%")

    def _day_progress(self) -> float:
        if not self.running and self.elapsed.total_seconds() <= 0:
            return 0.0
        elapsed = self._elapsed_seconds()
        span = max(1.0, self.market.engine.time_span * 60)
        return min(1.0, elapsed / span)

    def _update_charts(self) -> None:
        engine = self.market.engine
        series = [(point["day"], float(point["close"])) for point in engine.price_path]
        index_series = [(point["day"], float(point["close"]))
                        for point in self.market.index.path if point["day"] is not None]
        self.intraday_chart.set_data(series, index_series,
                                     float(engine.open_price),
                                     f"分时 · {self.config.symbol}")
        if self.recent_kline is not None and len(self.recent_kline):
            self.kline_chart.set_data(self.recent_kline,
                                      f"日K · {self.config.symbol}")

    def _update_side(self, engine) -> None:
        snapshot = self.market.index.snapshot()
        index_values = [float(point["close"]) for point in self.market.index.path]
        self.index_panel.update_index(snapshot, self.market.sentiment,
                                      self.market.news["text"] if self.market.news else "",
                                      index_values)
        asks = [(float(self.market.engine.asks[level][0].price),
                 sum(order.remaining for order in self.market.engine.asks[level])
                 // self.config.lot_size)
                for level in self.market.engine.ask_prices[:5]]
        bids = [(float(self.market.engine.bids[level][0].price),
                 sum(order.remaining for order in self.market.engine.bids[level])
                 // self.config.lot_size)
                for level in reversed(self.market.engine.bid_prices[-5:])]
        self.order_book.set_book(asks, bids, float(engine.current_price),
                                 float(engine.close_price))

        kline = engine.intraday_kline or {}
        price = float(engine.current_price)
        prev_close = float(engine.close_price or engine.open_price)
        self.stats.set("open", f"{float(engine.open_price):.2f}")
        self.stats.set("high", f"{float(engine.high_price):.2f}", theme.UP)
        self.stats.set("low", f"{float(engine.low_price):.2f}", theme.DOWN)
        self.stats.set("prev", f"{prev_close:.2f}")
        change = price - prev_close
        self.stats.set("change", f"{change:+.2f}", color_for(change))
        self.stats.set("amplitude", f"{float(kline.get('振幅', 0)):.2f}%")
        self.stats.set("volume", f"{float(kline.get('Volume', 0)):,.0f}")
        self.stats.set("turnover", f"{float(kline.get('换手率', 0)):.2f}%")

        master = self.market.master_account
        market_value = price * master.total_stocks
        total = master.get_portfolio_value(engine.current_price)
        unrealized = total - master.cash - master.freeze_cash
        avg_cost = float(master.average_cost)
        today_pnl = total - self.day_start_equity
        total_return = (total - self.initial_equity) / self.initial_equity * 100
        self.portfolio.update_account(
            total=total, cash=master.cash, market_value=market_value,
            position=master.total_stocks, tradable=master.tradable_stocks,
            avg_cost=avg_cost, price=price, unrealized=float(unrealized),
            today_pnl=float(today_pnl), total_return=float(total_return))
        self.ticket.refresh_context(price, float(engine.best_bid_price() or 0),
                                    float(engine.best_ask_price() or 0),
                                    float(master.cash), master.tradable_stocks)

    def _update_tables(self, engine) -> None:
        master_id = str(self.market.master_account.user_id)
        self.orders_panel.set_orders(engine.open_orders_for(master_id))
        self.trades_panel.set_trades(engine.trades)
        master = self.market.master_account
        price = float(engine.current_price)
        unrealized = float(master.get_portfolio_value(engine.current_price)
                           - master.cash - master.freeze_cash)
        self.positions_panel.update_position(
            self.config.symbol, master.total_stocks, master.tradable_stocks,
            float(master.average_cost), price, unrealized)

    def _update_status(self) -> None:
        self.sentiment_label.setText(f"情绪 {self.market.sentiment:+.2f}")
        news = self.market.news["text"] if self.market.news else ""
        self.news_label.setText(f"消息 {news}" if news else "消息 -")
        self.latency_label.setText(f"刷新 {self.refresh_cost_ms:.1f} ms")
        self.message_label.setText(self._message)

    def _msg(self, text: str) -> None:
        self._message = text
        if hasattr(self, "message_label"):
            self.message_label.setText(text)

    # ------------------------------------------------------------------ 交易
    def _toggle_trading(self) -> None:
        if self.running:
            self.elapsed += datetime.now() - self.start_time
            self.start_time = None
            self.running = False
            self.timer.stop()
            self.start_button.setText("继续")
            self.start_button.setObjectName("primaryButton")
            self._msg("已暂停")
            return
        if self.start_time is None and self.elapsed.total_seconds() <= 0:
            self.market.engine.initialize_data()
            self.day_start_equity = self._equity()
            self._msg("开盘，开始交易")
        else:
            self._msg("继续交易")
        self.start_time = datetime.now()
        self.timer.start(800)
        self.running = True
        self.start_button.setText("暂停")

    def _elapsed_seconds(self) -> float:
        seconds = self.elapsed.total_seconds()
        if self.start_time is not None:
            seconds += (datetime.now() - self.start_time).total_seconds()
        return seconds

    def _on_tick(self) -> None:
        try:
            self.market.run_market()
            self._refresh_all()
        except Exception as exc:     # 防止单次异常打断 UI
            self.timer.stop()
            self.running = False
            self._msg(f"运行异常：{exc}")
            QMessageBox.critical(self, "运行异常", str(exc))
            return
        if self._elapsed_seconds() >= self.market.engine.time_span * 60:
            self._end_day()

    def _end_day(self) -> None:
        self.timer.stop()
        self.running = False
        self.market.close_market()
        self._sync_kline_row()
        self._refresh_all()
        self._msg(f"{self.market.date_array[self.market.date_index]} 收盘结算完成（已实现盈亏 "
                  f"{fmt_money(self.market.master_account.realized_pnl_day)}）")
        total_days = len(self.market.date_array)
        if self.market.date_index + 1 >= total_days:
            self._game_over()
            return
        self.market.date_index += 1
        self.market.build_market(self.market.last_close)
        self.start_time = None
        self.elapsed = timedelta(0)
        self.start_button.setText("开始交易")
        self.day_start_equity = self._equity()
        self._refresh_all()

    def _game_over(self) -> None:
        master = self.market.master_account
        price = self.market.engine.current_price
        total = master.get_portfolio_value(price)
        total_return = (total - self.initial_equity) / self.initial_equity * 100
        QMessageBox.information(
            self, "游戏结束",
            f"共完成 {len(self.market.date_array)} 个交易日\n"
            f"收盘价：{price}\n总资产：{fmt_money(total)}\n"
            f"总收益率：{total_return:+.2f}%")
        self.start_button.setEnabled(False)

    def _on_buy(self, price: float, lots: int) -> None:
        if self._do_trade("BUY", price, lots):
            self._refresh_all()

    def _on_sell(self, price: float, lots: int) -> None:
        if self._do_trade("SELL", price, lots):
            self._refresh_all()

    def _do_trade(self, side: str, price: float, lots: int) -> bool:
        master = self.market.master_account
        value = Decimal(str(price))
        ok = (master.buy(self.config.symbol, lots, value, self.market.engine)
              if side == "BUY"
              else master.sell(self.config.symbol, lots, value, self.market.engine))
        if not ok:
            self._msg("下单失败：资金或持仓不足 / 价格非法")
            return False
        action = "买入" if side == "BUY" else "卖出"
        self._msg(f"{action} {lots} 手 @ {price:.2f} 已提交")
        return True

    def _buy_from_ticket(self) -> None:
        price, lots = self.ticket._parse()
        if price is not None:
            self.ticket.buy_clicked.emit(price, lots)

    def _sell_from_ticket(self) -> None:
        price, lots = self.ticket._parse()
        if price is not None:
            self.ticket.sell_clicked.emit(price, lots)

    def _on_cancel_order(self, order_id: str) -> None:
        if self.market.engine and self.market.engine.cancel_order(order_id):
            self._msg(f"已撤单 {order_id}")
            self._refresh_all()

    # ------------------------------------------------------------------ 存档
    def _save_game(self) -> None:
        try:
            path = self.market.save()
            self._msg(f"存档已保存：{path}")
        except Exception as exc:
            QMessageBox.warning(self, "保存失败", str(exc))

    def _load_game(self) -> None:
        if self.running:
            QMessageBox.warning(self, "提示", "请先暂停再读取存档")
            return
        answer = QMessageBox.question(self, "读取存档", "读取存档会覆盖当前进度，是否继续？")
        if answer != QMessageBox.Yes:
            return
        if not self._resume_game():
            QMessageBox.warning(self, "读取失败", "没有可用的存档")
            return
        self.start_time = None
        self.elapsed = timedelta(0)
        self.running = False
        self.timer.stop()
        self.start_button.setText("开始交易")
        self.start_button.setEnabled(True)
        self.day_start_equity = self._equity()
        self._refresh_all()
        self._msg("存档已读取")

    def closeEvent(self, event):
        try:
            self.market.save()
        except Exception:
            pass
        super().closeEvent(event)


def run() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    theme.apply_theme(app)
    window = StockTraderUI()
    window.show()
    return app.exec()
