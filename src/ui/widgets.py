# -*- coding: utf-8 -*-
"""专业交易终端面板组件。"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QFont, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QSizePolicy, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from . import theme
from .charts import Sparkline


def fmt_money(value) -> str:
    try:
        return f"{float(value):,.2f}"
    except (TypeError, ValueError):
        return "--"


def fmt_qty(value) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "--"


def fmt_compact(value) -> str:
    """大数字压缩显示：亿 / 万。"""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "--"
    if abs(number) >= 1e8:
        return f"{number / 1e8:.2f}亿"
    if abs(number) >= 1e4:
        return f"{number / 1e4:.0f}万"
    return f"{number:,.0f}"


def color_for(value: float) -> str:
    if value > 0:
        return theme.UP
    if value < 0:
        return theme.DOWN
    return theme.TEXT_DIM


class Card(QFrame):
    """深色卡片容器（标题 + 内容）。"""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(12, 10, 12, 12)
        self._layout.setSpacing(8)
        self._title_label: Optional[QLabel] = None
        if title:
            self._title_label = QLabel(title)
            self._title_label.setObjectName("cardTitle")
            self._layout.addWidget(self._title_label)
        self._content = QVBoxLayout()
        self._content.setContentsMargins(0, 0, 0, 0)
        self._content.setSpacing(6)
        self._layout.addLayout(self._content)

    def content(self) -> QVBoxLayout:
        return self._content

    def add_row(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self._content.addWidget(widget, stretch)
        return widget

    def add_layout(self, layout) -> None:
        self._content.addLayout(layout)

    def set_title(self, text: str) -> None:
        if self._title_label is not None:
            self._title_label.setText(text)


class StatPair(QWidget):
    """指标网格：每个指标「名称在上、数值在下」，可多列排布。"""

    def __init__(self, items: Sequence[Tuple[str, str]], columns: int = 2, parent=None):
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(10)
        layout.setVerticalSpacing(6)
        self.values: Dict[str, QLabel] = {}
        for index, (name, key) in enumerate(items):
            row, col = divmod(index, columns)
            cell = QWidget()
            cell_layout = QVBoxLayout(cell)
            cell_layout.setContentsMargins(0, 0, 0, 0)
            cell_layout.setSpacing(0)
            name_label = QLabel(name)
            name_label.setObjectName("statName")
            value_label = QLabel("--")
            value_label.setObjectName("statValue")
            cell_layout.addWidget(name_label)
            cell_layout.addWidget(value_label)
            layout.addWidget(cell, row, col)
            self.values[key] = value_label
        for col in range(columns):
            layout.setColumnStretch(col, 1)

    def set(self, key: str, text: str, color: str = theme.TEXT) -> None:
        label = self.values.get(key)
        if label is None:
            return
        label.setText(text)
        label.setStyleSheet(f"color: {color};")


class IndexPanel(Card):
    """大盘指数 + 情绪/消息。"""

    def __init__(self, parent=None):
        super().__init__("大盘", parent)
        self.setFixedHeight(120)

        top = QHBoxLayout()
        self.value_label = QLabel("3200.00")
        self.value_label.setFont(QFont(theme.FONT_NUM, 18, QFont.Bold))
        self.value_label.setStyleSheet(f"color: {theme.GOLD};")
        self.change_label = QLabel("+0.00  +0.00%")
        self.change_label.setFont(QFont(theme.FONT_NUM, 10, QFont.Bold))
        top.addWidget(self.value_label)
        top.addSpacing(8)
        top.addWidget(self.change_label)
        top.addStretch(1)
        self.news_label = QLabel("")
        self.news_label.setObjectName("muted")
        top.addWidget(self.news_label)
        self.add_layout(top)

        self.spark = Sparkline()
        self.add_row(self.spark)

        bottom = QHBoxLayout()
        self.sentiment_label = QLabel("情绪 0.00")
        self.sentiment_label.setObjectName("dim")
        self.sub_label = QLabel("")
        self.sub_label.setObjectName("muted")
        bottom.addWidget(self.sentiment_label)
        bottom.addStretch(1)
        bottom.addWidget(self.sub_label)
        self.add_layout(bottom)

    def update_index(self, snapshot: dict, sentiment: float, news: str,
                     values: Sequence[float]) -> None:
        self.value_label.setText(f"{snapshot['level']:.2f}")
        change = snapshot["change"]
        pct = snapshot["change_pct"]
        color = color_for(change)
        self.change_label.setStyleSheet(f"color: {color};")
        self.change_label.setText(f"{change:+.2f}  {pct:+.2f}%")
        self.news_label.setText(f"[{news}]" if news else "")
        self.news_label.setStyleSheet(f"color: {theme.UP if news == '利好' else theme.DOWN};")
        self.sentiment_label.setText(f"情绪 {sentiment:+.2f}")
        self.sentiment_label.setStyleSheet(f"color: {color_for(sentiment)};")
        self.sub_label.setText(f"高 {snapshot['high']:.2f}  低 {snapshot['low']:.2f}")
        self.spark.set_data(list(values), theme.GOLD)


class OrderBookWidget(QWidget):
    """五档盘口（自绘深度条）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(140)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._asks: List[Tuple[float, int]] = []
        self._bids: List[Tuple[float, int]] = []
        self._last = 0.0
        self._prev_close = 0.0

    def set_book(self, asks, bids, last_price: float, prev_close: float = 0.0) -> None:
        self._asks = list(asks)
        self._bids = list(bids)
        self._last = float(last_price or 0)
        self._prev_close = float(prev_close or last_price or 0)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), Qt.transparent)
        rows = 11
        header = 16
        height = max(self.height() - header, rows * 12)
        row_h = height / rows
        width = self.width()
        rows_data = []
        for index in range(5, 0, -1):
            price, qty = (self._asks[index - 1] if len(self._asks) >= index
                          else (0.0, 0))
            rows_data.append((f"卖{index}", price, qty, "ask"))
        rows_data.append(("现价", self._last, 0, "last"))
        for index in range(1, 6):
            price, qty = (self._bids[index - 1] if len(self._bids) >= index
                          else (0.0, 0))
            rows_data.append((f"买{index}", price, qty, "bid"))

        max_qty = max([q for _n, _p, q, _s in rows_data] + [1])
        painter.setFont(QFont(theme.FONT_UI, 11))
        _text = painter
        for index, (name, price, qty, side) in enumerate(rows_data):
            y = header + index * row_h
            center_y = y + row_h / 2 + 3
            if side == "last":
                up = self._last >= self._prev_close if self._prev_close else True
                color = theme.UP if up else theme.DOWN
                painter.setPen(QPen(theme.qcolor(theme.BORDER), 1))
                painter.drawLine(QPointF(0, y), QPointF(width, y))
                painter.drawLine(QPointF(0, y + row_h), QPointF(width, y + row_h))
                painter.setFont(QFont(theme.FONT_NUM, 14, QFont.Bold))
                painter.setPen(theme.qcolor(color))
                painter.drawText(QRectF(0, y, width * 0.45, row_h),
                                 Qt.AlignVCenter | Qt.AlignLeft, "现价")
                painter.drawText(QRectF(0, y, width, row_h),
                                 Qt.AlignVCenter | Qt.AlignRight,
                                 f"{self._last:.2f}" if self._last else "--")
                painter.setFont(QFont(theme.FONT_UI, 11))
                continue
            # 深度条（右侧）
            if qty > 0:
                bar_width = width * 0.38 * (qty / max_qty)
                tint = theme.DOWN if side == "ask" else theme.UP
                painter.fillRect(QRectF(width - bar_width, y + 1, bar_width,
                                        row_h - 2), theme.qcolor(tint, 26))
            painter.setPen(theme.qcolor(theme.TEXT_MUTED))
            painter.drawText(QRectF(0, y, width * 0.25, row_h),
                             Qt.AlignVCenter | Qt.AlignLeft, name)
            price_color = theme.TEXT_DIM
            if self._last and price:
                price_color = theme.UP if price >= self._last else theme.DOWN
            if side == "ask":
                price_color = theme.DOWN
            elif side == "bid":
                price_color = theme.UP
            painter.setPen(theme.qcolor(price_color))
            painter.drawText(QRectF(0, y, width * 0.60, row_h),
                             Qt.AlignVCenter | Qt.AlignRight,
                             f"{price:.2f}" if price else "--")
            painter.setPen(theme.qcolor(theme.TEXT_DIM))
            painter.drawText(QRectF(0, y, width, row_h),
                             Qt.AlignVCenter | Qt.AlignRight,
                             f"{qty:,}" if qty else "-")

        painter.setPen(theme.qcolor(theme.TEXT_MUTED))
        painter.setFont(QFont(theme.FONT_UI, 10))
        painter.drawText(QRectF(0, 0, width * 0.25, 14), Qt.AlignLeft, "档位")
        painter.drawText(QRectF(0, 0, width * 0.60, 14), Qt.AlignRight, "价格")
        painter.drawText(QRectF(0, 0, width, 14), Qt.AlignRight, "数量(手)")


class PortfolioPanel(Card):
    """资产 / 收益概览。"""

    def __init__(self, parent=None):
        super().__init__("资产", parent)
        self.stat = StatPair([
            ("总资产", "total"), ("可用资金", "cash"),
            ("持仓市值", "market"), ("持仓/可卖", "position"),
            ("成本/现价", "cost"), ("总盈亏", "total_pnl"),
            ("今日盈亏", "today"), ("总收益率", "return"),
        ], columns=2)
        self.add_row(self.stat)
        self.setFixedHeight(205)

    def update_account(self, *, total, cash, market_value, position, tradable,
                       avg_cost, price, total_pnl, today_pnl, total_return) -> None:
        self.stat.set("total", fmt_money(total))
        self.stat.set("cash", fmt_money(cash))
        self.stat.set("market", fmt_money(market_value))
        self.stat.set("position", f"{fmt_compact(position)} / {fmt_compact(tradable)}",
                      theme.TEXT)
        self.stat.set("cost", f"{avg_cost:.2f} / {price:.2f}")
        self.stat.set("total_pnl", f"{total_pnl:+,.2f}", color_for(total_pnl))
        self.stat.set("today", f"{today_pnl:+,.2f}", color_for(today_pnl))
        self.stat.set("return", f"{total_return:+.2f}%", color_for(total_return))


class TradeTicket(Card):
    """下单面板。"""

    buy_clicked = Signal(float, int)
    sell_clicked = Signal(float, int)

    def __init__(self, parent=None):
        super().__init__("交易", parent)
        self.setFixedHeight(245)
        self._price_step = 0.01

        def make_row(label: str, with_step: bool):
            row = QHBoxLayout()
            name = QLabel(label)
            name.setObjectName("statName")
            name.setFixedWidth(30)
            row.addWidget(name)
            edit = QLineEdit()
            edit.setAlignment(Qt.AlignRight)
            edit.setFixedHeight(28)
            row.addWidget(edit, 1)
            minus = plus = None
            if with_step:
                minus = QPushButton("-")
                minus.setObjectName("stepButton")
                minus.setFixedWidth(28)
                minus.setFixedHeight(28)
                plus = QPushButton("+")
                plus.setObjectName("stepButton")
                plus.setFixedWidth(28)
                plus.setFixedHeight(28)
                row.addWidget(minus)
                row.addWidget(plus)
            return row, edit, minus, plus

        price_row, self.price_edit, price_minus, price_plus = make_row("价格", True)
        self.add_layout(price_row)

        price_quick = QHBoxLayout()
        price_quick.setSpacing(4)
        for label, mode in (("买一", "bid"), ("现价", "last"), ("卖一", "ask")):
            button = QPushButton(label)
            button.setObjectName("ghostButton")
            button.setFixedHeight(22)
            price_quick.addWidget(button)
            button.clicked.connect(lambda _=False, m=mode: self._set_price_mode(m))
        price_quick.addStretch(1)
        self.add_layout(price_quick)

        amount_row, self.amount_edit, amount_minus, amount_plus = make_row("数量", True)
        self.amount_edit.setPlaceholderText("手")
        self.amount_edit.setText("10")
        self.add_layout(amount_row)

        quick = QHBoxLayout()
        quick.setSpacing(4)
        for label, lots in (("1手", 1), ("5手", 5), ("10手", 10), ("半仓", -1), ("全仓", -2)):
            button = QPushButton(label)
            button.setObjectName("ghostButton")
            button.setFixedHeight(22)
            quick.addWidget(button)
            button.clicked.connect(lambda _=False, n=lots: self._set_quick(n))
        self.add_layout(quick)

        action = QHBoxLayout()
        self.buy_button = QPushButton("买入")
        self.buy_button.setObjectName("buyButton")
        self.sell_button = QPushButton("卖出")
        self.sell_button.setObjectName("sellButton")
        action.addWidget(self.buy_button, 1)
        action.addWidget(self.sell_button, 1)
        self.add_layout(action)

        self.available_label = QLabel("可用 -- | 可卖 --")
        self.available_label.setObjectName("muted")
        self.add_row(self.available_label)

        # 下单反馈（成交/挂单/失败原因）：独立于行情刷新，不会被下一 tick 覆盖
        self.feedback_label = QLabel("")
        self.feedback_label.setObjectName("feedback")
        self.add_row(self.feedback_label)

        price_minus.clicked.connect(lambda: self._step_price(-1))
        price_plus.clicked.connect(lambda: self._step_price(1))
        amount_minus.clicked.connect(lambda: self._step_lots(-1))
        amount_plus.clicked.connect(lambda: self._step_lots(1))
        self.buy_button.clicked.connect(self._emit_buy)
        self.sell_button.clicked.connect(self._emit_sell)

        self._cash = 0.0
        self._tradable = 0
        self._last_price = 0.0
        self._best_bid = 0.0
        self._best_ask = 0.0
        self._price_initialized = False

    # ---- 外部刷新 ----
    def refresh_context(self, last_price: float, best_bid: float, best_ask: float,
                        cash: float, tradable: int) -> None:
        self._last_price = float(last_price or 0)
        self._best_bid = float(best_bid or 0)
        self._best_ask = float(best_ask or 0)
        self._cash = float(cash or 0)
        self._tradable = int(tradable or 0)
        # 价格框只在第一次自动填一次，之后不随 tick 跳动（可点 买一/现价/卖一 手动更新）
        if not self._price_initialized:
            self.price_edit.setText(f"{self._last_price:.2f}")
            self._price_initialized = True
        self.available_label.setText(
            f"可用 ¥{self._cash:,.0f} | 可卖 {self._tradable:,} 股")

    def _set_price_mode(self, mode: str) -> None:
        value = {"bid": self._best_bid, "last": self._last_price,
                 "ask": self._best_ask}.get(mode, 0.0)
        if value > 0:
            self.price_edit.setText(f"{value:.2f}")

    def set_feedback(self, text: str, color: str = "") -> None:
        self.feedback_label.setText(text)
        self.feedback_label.setStyleSheet(f"color: {color or theme.TEXT_MUTED};")

    def set_actions_enabled(self, enabled: bool) -> None:
        """未开始交易/已收盘时禁用买入、卖出按钮。"""
        self.buy_button.setEnabled(bool(enabled))
        self.sell_button.setEnabled(bool(enabled))

    def _step_price(self, direction: int) -> None:
        try:
            value = float(self.price_edit.text() or self._last_price)
        except ValueError:
            value = self._last_price
        value = max(0.01, round(value + direction * self._price_step, 2))
        self.price_edit.setText(f"{value:.2f}")

    def _step_lots(self, direction: int) -> None:
        try:
            lots = int(self.amount_edit.text() or 0)
        except ValueError:
            lots = 0
        self.amount_edit.setText(str(max(1, lots + direction)))

    def _set_quick(self, lots: int) -> None:
        if lots > 0:
            self.amount_edit.setText(str(lots))
            return
        price = self._last_price or self._best_ask or self._best_bid or 1.0
        if lots == -1:      # 半仓
            budget = self._cash * 0.5
        else:               # 全仓
            budget = self._cash * 0.95
        count = int(budget / (price * 100))
        self.amount_edit.setText(str(max(1, count)))

    def _parse(self):
        try:
            price = round(float(self.price_edit.text()), 2)
        except (TypeError, ValueError):
            return None, None
        try:
            lots = int(self.amount_edit.text())
        except (TypeError, ValueError):
            return None, None
        if price <= 0 or lots <= 0:
            return None, None
        return price, lots

    def _emit_buy(self) -> None:
        price, lots = self._parse()
        if price is None:
            self.set_feedback("请输入有效的价格和数量（手）", theme.GOLD)
            return
        self.buy_clicked.emit(price, lots)

    def _emit_sell(self) -> None:
        price, lots = self._parse()
        if price is None:
            self.set_feedback("请输入有效的价格和数量（手）", theme.GOLD)
            return
        self.sell_clicked.emit(price, lots)


class _TablePanel(Card):
    """带表格的卡片基类。"""

    def __init__(self, title: str, columns: Sequence[str], parent=None):
        super().__init__(title, parent)
        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(list(columns))
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        # 全部列使用 Stretch；不要再开 StretchLastSection，否则最后一列按内容宽度撑大表格出现横向滚动条
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.add_row(self.table, 1)

    def _set_row(self, row: int, values: Sequence[str],
                 colors: Optional[Sequence[str]] = None) -> None:
        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if colors and col < len(colors):
                item.setForeground(QBrush(theme.qcolor(colors[col])))
            self.table.setItem(row, col, item)


class OrdersPanel(_TablePanel):
    """当前委托 + 撤单。"""

    cancel_requested = Signal(str)

    def __init__(self, title: str = "委托", parent=None):
        _TablePanel.__init__(self, title, ["时间", "方向", "价格", "数量", "剩余"], parent)
        buttons = QHBoxLayout()
        self.cancel_button = QPushButton("撤单")
        self.cancel_all_button = QPushButton("全撤")
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.cancel_all_button)
        self.add_layout(buttons)
        self._order_ids: List[str] = []
        self.cancel_button.clicked.connect(self._cancel_selected)
        self.cancel_all_button.clicked.connect(self._cancel_all)

    def set_orders(self, orders) -> None:
        self._order_ids = [order.order_id for order in orders]
        self.table.setRowCount(len(orders))
        for row, order in enumerate(orders):
            side_color = theme.UP if order.side == "BUY" else theme.DOWN
            timestamp = datetime.fromtimestamp(order.timestamp).strftime("%H:%M:%S")
            self._set_row(row, [timestamp, "买入" if order.side == "BUY" else "卖出",
                                f"{order.price:.2f}", f"{order.quantity:,}",
                                f"{order.remaining:,}"],
                          [theme.TEXT_MUTED, side_color, side_color, theme.TEXT, theme.TEXT])
        if not orders:
            self.table.setRowCount(0)

    def _cancel_selected(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._order_ids):
            self.cancel_requested.emit(self._order_ids[row])

    def _cancel_all(self) -> None:
        for order_id in list(self._order_ids):
            self.cancel_requested.emit(order_id)


class TradesPanel(_TablePanel):
    """成交明细。"""

    def __init__(self, title: str = "成交", parent=None):
        _TablePanel.__init__(self, title, ["时间", "方向", "价格", "数量(股)"], parent)

    def set_trades(self, trades) -> None:
        rows = list(trades)[-60:][::-1]
        self.table.setRowCount(len(rows))
        for row, trade in enumerate(rows):
            aggressor = trade.get("aggressor_id")
            is_buy = aggressor == trade.get("buy_id")
            side = "主动买" if is_buy else "主动卖"
            color = theme.UP if is_buy else theme.DOWN
            timestamp = datetime.fromtimestamp(trade["timestamp"]).strftime("%H:%M:%S")
            self._set_row(row, [timestamp, side, f"{float(trade['price']):.2f}",
                                f"{int(trade['qty']):,}"],
                          [theme.TEXT_MUTED, color, theme.TEXT, theme.TEXT])


class PositionsPanel(_TablePanel):
    """持仓（单标的）。"""

    def __init__(self, title: str = "持仓", parent=None):
        _TablePanel.__init__(self, title, ["持仓", "可卖", "成本", "现价"], parent)

    def update_position(self, total: int, tradable: int,
                        avg_cost: float, price: float) -> None:
        self.table.setRowCount(1)
        self._set_row(0, [fmt_compact(total), fmt_compact(tradable),
                          f"{avg_cost:.2f}", f"{price:.2f}"],
                      [theme.TEXT, theme.TEXT, theme.TEXT_DIM, theme.TEXT])


def _configure_table(columns: Sequence[str]) -> QTableWidget:
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(list(columns))
    table.verticalHeader().setVisible(False)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setShowGrid(False)
    table.setAlternatingRowColors(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    return table


def _set_table_row(table: QTableWidget, row: int, values: Sequence[str],
                   colors: Optional[Sequence[str]] = None) -> None:
    for col, value in enumerate(values):
        item = QTableWidgetItem(value)
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        if colors and col < len(colors):
            item.setForeground(QBrush(theme.qcolor(colors[col])))
        table.setItem(row, col, item)


class OrdersDialog(QDialog):
    """当前委托窗口（从顶部菜单打开，不占用右侧面板）。"""

    cancel_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("当前委托")
        self.resize(780, 440)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        self.table = _configure_table(["时间", "方向", "价格", "数量", "剩余"])
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        self.info_label = QLabel("暂无委托")
        self.info_label.setObjectName("muted")
        buttons.addWidget(self.info_label, 1)
        self.cancel_button = QPushButton("撤单")
        self.cancel_all_button = QPushButton("全撤")
        close_button = QPushButton("关闭")
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.cancel_all_button)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)
        self._order_ids: List[str] = []
        self.cancel_button.clicked.connect(self._cancel_selected)
        self.cancel_all_button.clicked.connect(self._cancel_all)
        close_button.clicked.connect(self.close)

    def refresh(self, orders) -> None:
        orders = list(orders)
        self._order_ids = [order.order_id for order in orders]
        self.table.setRowCount(len(orders))
        for row, order in enumerate(orders):
            side_color = theme.UP if order.side == "BUY" else theme.DOWN
            timestamp = datetime.fromtimestamp(order.timestamp).strftime("%H:%M:%S")
            _set_table_row(self.table, row,
                           [timestamp, "买入" if order.side == "BUY" else "卖出",
                            f"{order.price:.2f}", f"{order.quantity:,}",
                            f"{order.remaining:,}"],
                           [theme.TEXT_MUTED, side_color, side_color, theme.TEXT, theme.TEXT])
        self.info_label.setText(f"共 {len(orders)} 笔未成交委托")

    def _cancel_selected(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self._order_ids):
            self.cancel_requested.emit(self._order_ids[row])

    def _cancel_all(self) -> None:
        for order_id in list(self._order_ids):
            self.cancel_requested.emit(order_id)


class TradesDialog(QDialog):
    """成交明细窗口。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("成交明细")
        self.resize(780, 480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        self.table = _configure_table(["时间", "方向", "价格", "数量(股)", "金额"])
        layout.addWidget(self.table, 1)
        bottom = QHBoxLayout()
        self.info_label = QLabel("暂无成交")
        self.info_label.setObjectName("muted")
        bottom.addWidget(self.info_label, 1)
        close_button = QPushButton("关闭")
        bottom.addWidget(close_button)
        layout.addLayout(bottom)
        close_button.clicked.connect(self.close)

    def refresh(self, trades) -> None:
        rows = list(trades)[-200:][::-1]
        self.table.setRowCount(len(rows))
        for row, trade in enumerate(rows):
            is_buy = trade.get("aggressor_id") == trade.get("buy_id")
            side = "主动买" if is_buy else "主动卖"
            color = theme.UP if is_buy else theme.DOWN
            timestamp = datetime.fromtimestamp(trade["timestamp"]).strftime("%H:%M:%S")
            price = float(trade["price"])
            qty = int(trade["qty"])
            _set_table_row(self.table, row,
                           [timestamp, side, f"{price:.2f}", f"{qty:,}",
                            f"{price * qty:,.2f}"],
                           [theme.TEXT_MUTED, color, theme.TEXT, theme.TEXT, theme.TEXT])
        self.info_label.setText(f"最近 {len(rows)} 笔成交")

