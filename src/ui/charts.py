# -*- coding: utf-8 -*-
"""自绘图表（QPainter）：分时图、日 K 线、迷你走势。

不使用 matplotlib，避免每 tick 全量重绘带来的 200ms+ 开销；
绘图开销通常在 1~3ms，并且样式可控（深色终端风格、十字光标）。
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import List, Optional, Sequence, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter,
                           QPainterPath, QPen)
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme


def _pen(color: str, width: float = 1.0, dashed: bool = False,
         alpha: int = 255) -> QPen:
    pen = QPen(theme.qcolor(color, alpha))
    pen.setWidthF(width)
    if dashed:
        pen.setStyle(Qt.DashLine)
    pen.setCapStyle(Qt.RoundCap)
    return pen


def _text(painter: QPainter, x: float, y: float, text: str,
          color: str = theme.TEXT_DIM, size: int = 9, bold: bool = False,
          align: str = "left") -> None:
    font = QFont(theme.FONT_NUM if _is_number(text) else theme.FONT_UI, size)
    font.setBold(bold)
    painter.setFont(font)
    painter.setPen(theme.qcolor(color))
    metrics = painter.fontMetrics()
    width = metrics.horizontalAdvance(text)
    if align == "right":
        x -= width
    elif align == "center":
        x -= width / 2
    painter.drawText(QPointF(x, y), text)


def _is_number(text: str) -> bool:
    return any(ch.isdigit() for ch in text)


def _nice_ticks(low: float, high: float, count: int = 5) -> List[float]:
    if high <= low:
        high = low + 0.01
    span = high - low
    raw_step = span / max(1, count - 1)
    magnitude = 10 ** math.floor(math.log10(max(raw_step, 1e-9)))
    for factor in (1, 2, 2.5, 5, 10):
        step = factor * magnitude
        if step >= raw_step:
            break
    start = math.floor(low / step) * step
    ticks = []
    value = start
    while value <= high + step * 0.5:
        # 只保留落在 [low, high] 内的刻度：否则超出上界的刻度会画到标题区（横穿「日K」字样）
        if low - 1e-9 <= value <= high + 1e-9:
            ticks.append(round(value, 6))
        value += step
    return ticks


class ChartBase(QWidget):
    """图表基类：深色背景、网格、十字光标。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(120)
        self._cursor: Optional[QPointF] = None
        self._plot = QRectF()
        self._title = ""
        self._subtitle = ""

    # ---- 基础绘制 ----
    def _painter(self) -> QPainter:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), theme.qcolor(theme.PANEL))
        painter.setBrush(Qt.NoBrush)
        self._plot = QRectF(56, 32, max(10, self.width() - 72),
                            max(10, self.height() - 56))
        return painter

    def _draw_header(self, painter: QPainter) -> None:
        _text(painter, 12, 14, self._title, theme.TEXT, 10, True)
        if self._subtitle:
            _text(painter, self._plot.right(), 14, self._subtitle,
                  theme.TEXT_MUTED, 9, align="right")

    def _draw_grid(self, painter: QPainter, ticks: Sequence[float],
                   low: float, high: float, fmt="{:.2f}",
                   x_labels: Optional[Sequence[Tuple[float, str]]] = None) -> None:
        painter.setPen(_pen(theme.GRID, 1))
        span = max(high - low, 1e-9)
        for value in ticks:
            y = self._plot.bottom() - (value - low) / span * self._plot.height()
            painter.drawLine(QPointF(self._plot.left(), y),
                             QPointF(self._plot.right(), y))
            _text(painter, self._plot.left() - 6, y + 3.5, fmt.format(value),
                  theme.TEXT_MUTED, 9, align="right")
        if x_labels:
            for frac, label in x_labels:
                x = self._plot.left() + frac * self._plot.width()
                painter.setPen(_pen(theme.GRID, 1, dashed=True, alpha=160))
                painter.drawLine(QPointF(x, self._plot.top()),
                                 QPointF(x, self._plot.bottom()))
                _text(painter, x, self._plot.bottom() + 15, label,
                      theme.TEXT_MUTED, 9, align="center")

    def _draw_crosshair(self, painter: QPainter, y_fmt="{:.2f}",
                        label_at=None) -> None:
        if self._cursor is None or not self._plot.contains(self._cursor):
            return
        x = self._cursor.x()
        y = self._cursor.y()
        painter.setPen(_pen(theme.CROSS, 1, dashed=True))
        painter.drawLine(QPointF(x, self._plot.top()), QPointF(x, self._plot.bottom()))
        painter.drawLine(QPointF(self._plot.left(), y), QPointF(self._plot.right(), y))
        if label_at:
            text = label_at(x, y)
            if text:
                painter.setBrush(QBrush(theme.qcolor("#1B2434", 235)))
                painter.setPen(_pen(theme.BORDER, 1))
                metrics = painter.fontMetrics()
                width = metrics.horizontalAdvance(text) + 12
                rect = QRectF(self._plot.left() + 8, self._plot.top() + 8, width, 18)
                painter.drawRoundedRect(rect, 3, 3)
                _text(painter, rect.left() + 6, rect.center().y() + 4, text,
                      theme.TEXT, 9)

    # ---- 交互 ----
    def mouseMoveEvent(self, event):
        self._cursor = event.position()
        self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._cursor = None
        self.update()
        super().leaveEvent(event)


class IntradayChart(ChartBase):
    """个股分时 + 大盘（按开盘价归一）对比。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._series: List[Tuple[datetime, float]] = []
        self._index_series: List[Tuple[datetime, float]] = []
        self._open_price = 0.0
        self._prev_close = 0.0
        self._title = "分时"
        self._session_start: Optional[datetime] = None
        self._session_end: Optional[datetime] = None
        self._bucket_volumes: List[float] = []
        self._current_price = 0.0

    def set_data(self, series, index_series, open_price: float, title: str = "",
                 session_start: Optional[datetime] = None,
                 session_end: Optional[datetime] = None,
                 prev_close: Optional[float] = None,
                 bucket_volumes: Optional[Sequence[float]] = None,
                 current_price: Optional[float] = None) -> None:
        self._series = list(series)
        self._index_series = list(index_series)
        self._open_price = float(open_price or 0.0)
        self._prev_close = float(prev_close or 0.0)
        self._session_start = session_start
        self._session_end = session_end
        self._bucket_volumes = list(bucket_volumes or [])
        self._current_price = float(current_price or 0.0)
        if title:
            self._title = title
        if session_start is not None and session_end is not None:
            self._subtitle = (f"{session_start:%H:%M}–{session_end:%H:%M} 收市")
        else:
            self._subtitle = ""
        self.update()

    def paintEvent(self, event):
        painter = self._painter()
        self._draw_header(painter)
        full = self._plot

        # 固定交易时段：一开始就画出完整的 x 轴（09:30 ~ 收盘），而不是随数据伸缩
        t0 = self._session_start
        t1 = self._session_end
        if t0 is None or t1 is None:
            if self._series:
                t0, t1 = self._series[0][0], self._series[-1][0]
            else:
                today = datetime.today()
                t0 = datetime(today.year, today.month, today.day, 9, 30)
                t1 = t0 + timedelta(minutes=30)
        total = max((t1 - t0).total_seconds(), 1.0)
        duration_min = max(1, int(round(total / 60)))

        # 布局：上方价格区，下方分钟成交量区，最底部时间轴
        label_h = 20
        gap = 8
        usable_h = max(full.height() - label_h, 20.0)
        price_h = max(30.0, usable_h * 0.74)
        price_rect = QRectF(full.left(), full.top(), full.width(), price_h)
        vol_rect = QRectF(full.left(), price_rect.bottom() + gap, full.width(),
                          max(16.0, usable_h - price_h - gap))
        # 十字光标只作用于价格区；self._plot 指向价格区
        plot = price_rect
        self._plot = plot

        def x_of(t):
            frac = min(max((t - t0).total_seconds() / total, 0.0), 1.0)
            return plot.left() + frac * plot.width()

        # 纵轴以昨收为中心对称展开：昨收永远在价格区垂直中间，涨跌幅度视觉上对称
        reference = self._prev_close or self._open_price or 1.0
        if self._series:
            prices = [p for _t, p in self._series] + [reference]
            if self._current_price > 0:
                prices.append(self._current_price)
            max_dev = max(abs(p - reference) for p in prices)
            span = max(max_dev * 1.15, reference * 0.01)
        else:
            span = reference * 0.015
        low, high = reference - span, reference + span
        ticks = _nice_ticks(low, high, 5)

        def y_of(p):
            return plot.bottom() - (p - low) / (high - low) * plot.height()

        # 横向网格 + 左侧价格刻度
        painter.setPen(_pen(theme.GRID, 1))
        for value in ticks:
            y = y_of(value)
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            _text(painter, plot.left() - 6, y + 3.5, f"{value:.2f}",
                  theme.TEXT_MUTED, 9, align="right")

        # 时间刻度：按交易时长选步长（30 分钟→10 分钟一格；60 分钟→15 分钟一格）
        if duration_min >= 60:
            step = 15
        elif duration_min >= 30:
            step = 10
        elif duration_min >= 15:
            step = 5
        else:
            step = max(1, duration_min // 4)
        tick_times = []
        cursor_time = t0
        while cursor_time < t1 - timedelta(seconds=1):
            tick_times.append(cursor_time)
            cursor_time += timedelta(minutes=step)
        tick_times.append(t1)
        for i, tick_time in enumerate(tick_times):
            x = plot.left() + min(max((tick_time - t0).total_seconds() / total, 0.0), 1.0) * plot.width()
            if 0 < i < len(tick_times) - 1:
                painter.setPen(_pen(theme.GRID, 1, dashed=True, alpha=150))
                painter.drawLine(QPointF(x, price_rect.top()), QPointF(x, price_rect.bottom()))
                painter.drawLine(QPointF(x, vol_rect.top()), QPointF(x, vol_rect.bottom()))
            if i == 0:
                label, align, px = tick_time.strftime("%H:%M"), "left", x
            elif i == len(tick_times) - 1:
                label, align, px = f"{tick_time:%H:%M} 收市", "right", plot.right()
            else:
                label, align, px = tick_time.strftime("%H:%M"), "center", x
            _text(painter, px, vol_rect.bottom() + 15, label, theme.TEXT_MUTED, 9, align=align)

        # 每 10 个 tick 的成交量柱（下方子图）
        self._draw_volume_bars(painter, vol_rect, x_of, t0, total, reference)

        if not self._series:
            _text(painter, price_rect.center().x(), price_rect.center().y(),
                  "等待开盘…", theme.TEXT_MUTED, 10, align="center")
            return

        # 已收盘/未交易时段用一层淡色遮罩 + 竖虚线标出「当前时点」
        x_now = x_of(self._series[-1][0])
        if x_now < price_rect.right() - 1:
            shade = theme.qcolor(theme.PANEL_ALT, 90)
            painter.fillRect(QRectF(x_now, price_rect.top(), price_rect.right() - x_now,
                                    price_rect.height()), shade)
            painter.fillRect(QRectF(x_now, vol_rect.top(), vol_rect.right() - x_now,
                                    vol_rect.height()), shade)
            painter.setPen(_pen(theme.TEXT_MUTED, 1, dashed=True, alpha=120))
            painter.drawLine(QPointF(x_now, price_rect.top()), QPointF(x_now, price_rect.bottom()))
            painter.drawLine(QPointF(x_now, vol_rect.top()), QPointF(x_now, vol_rect.bottom()))

        # 面积 + 个股线
        path = QPainterPath()
        path.moveTo(QPointF(x_of(self._series[0][0]), plot.bottom()))
        for t, price in self._series:
            path.lineTo(QPointF(x_of(t), y_of(price)))
        path.lineTo(QPointF(x_of(self._series[-1][0]), plot.bottom()))
        path.closeSubpath()
        grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
        grad.setColorAt(0.0, theme.qcolor(theme.ACCENT, 90))
        grad.setColorAt(1.0, theme.qcolor(theme.ACCENT, 0))
        painter.fillPath(path, QBrush(grad))
        painter.setBrush(Qt.NoBrush)

        line = QPainterPath()
        line.moveTo(QPointF(x_of(self._series[0][0]), y_of(self._series[0][1])))
        for t, price in self._series[1:]:
            line.lineTo(QPointF(x_of(t), y_of(price)))
        painter.setPen(_pen(theme.ACCENT, 1.6))
        painter.drawPath(line)

        # 大盘归一（以个股开盘价为基准）
        if len(self._index_series) >= 2 and self._open_price > 0:
            ivalues = [v for _t, v in self._index_series]
            base = ivalues[0] or 1.0
            ipath = QPainterPath()
            for idx, (t, value) in enumerate(self._index_series):
                point = QPointF(x_of(t), y_of(self._open_price * value / base))
                if idx == 0:
                    ipath.moveTo(point)
                else:
                    ipath.lineTo(point)
            painter.setPen(_pen(theme.GOLD, 1.1, dashed=True, alpha=210))
            painter.drawPath(ipath)

        # 昨收参考线（固定在价格区垂直正中）
        if reference > 0:
            y_open = y_of(reference)
            painter.setPen(_pen(theme.TEXT_MUTED, 1, dashed=True, alpha=150))
            painter.drawLine(QPointF(plot.left(), y_open), QPointF(plot.right(), y_open))
            _text(painter, plot.right() - 4, y_open - 4, f"昨收 {reference:.2f}",
                  theme.TEXT_DIM, 9, align="right")

        # 最新价标记：用实时价（分时折线的最后一个点是上一分钟收盘价）
        last_price = self._current_price or self._series[-1][1]
        y_last = y_of(last_price)
        up = last_price >= reference if reference else True
        color = theme.UP if up else theme.DOWN
        painter.setPen(_pen(color, 1, dashed=True, alpha=170))
        painter.drawLine(QPointF(plot.left(), y_last), QPointF(plot.right(), y_last))
        painter.setBrush(QBrush(theme.qcolor(color)))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(plot.right() + 3, y_last - 8, 52, 16), 3, 3)
        _text(painter, plot.right() + 29, y_last + 4, f"{last_price:.2f}",
              "#FFFFFF", 9, True, align="center")

        # 高/低点标签
        hi_idx = max(range(len(self._series)), key=lambda i: self._series[i][1])
        lo_idx = min(range(len(self._series)), key=lambda i: self._series[i][1])
        for idx, color_tag in ((hi_idx, theme.UP), (lo_idx, theme.DOWN)):
            t, price = self._series[idx]
            painter.setBrush(QBrush(theme.qcolor(color_tag)))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(x_of(t), y_of(price)), 2.2, 2.2)

        # 图例（放在价格区右上角，避免和标题/时段文字重叠）
        _text(painter, plot.right(), plot.top() + 12, "个股", theme.ACCENT, 9, align="right")
        _text(painter, plot.right() - 34, plot.top() + 12, "大盘(归一)", theme.GOLD, 9, align="right")

        def label_at(x, y):
            frac = (x - plot.left()) / max(plot.width(), 1)
            t = t0 + (t1 - t0) * min(max(frac, 0.0), 1.0)
            price = high - (y - plot.top()) / max(plot.height(), 1) * (high - low)
            return f"{t.strftime('%H:%M')}   {price:.2f}"

        self._draw_crosshair(painter, label_at=label_at)

    def _draw_volume_bars(self, painter, rect: QRectF, x_of, t0: datetime,
                          total: float, reference: float) -> None:
        """分时图下方：每 10 个 tick 一根固定量柱（单位：手）。
        只画已经走完的 10 tick 段；当前未走完的段不画柱子、也不显示临时点。"""
        n = max(len(self._bucket_volumes), 1)
        volumes = list(self._bucket_volumes)
        bucket_seconds = max(total / n, 1.0)
        displayed = min(len(self._series), n)      # 已完成的聚合段数量
        # 每个已完成聚合段的收盘价（分时序列的点是「每 10 tick 结束时的成交价」）
        closes: List[Optional[float]] = [None] * n
        for t, price in self._series:
            idx = int(round((t - t0).total_seconds() / bucket_seconds)) - 1
            if 0 <= idx < n:
                closes[idx] = float(price)
        colors: List[str] = []
        prev: Optional[float] = reference
        last_close: Optional[float] = None
        for i in range(n):
            close = closes[i] if closes[i] is not None else last_close
            if close is None:
                colors.append(theme.TEXT_MUTED)
            else:
                if prev is None or close > prev:
                    colors.append(theme.UP)
                elif close < prev:
                    colors.append(theme.DOWN)
                else:
                    colors.append(theme.TEXT_DIM)
                prev = close
                last_close = close

        # 基线 + 说明文字
        painter.setPen(_pen(theme.BORDER, 1))
        painter.drawLine(QPointF(rect.left(), rect.bottom()),
                         QPointF(rect.right(), rect.bottom()))
        _text(painter, rect.left(), rect.top() + 8, "成交量(手)", theme.TEXT_MUTED, 9, align="left")
        shown_volumes = volumes[:displayed]
        max_vol = max(shown_volumes + [1.0])
        if any(vol > 0 for vol in shown_volumes):
            _text(painter, rect.right(), rect.top() + 8, f"最大 {max_vol:,.0f}",
                  theme.TEXT_MUTED, 9, align="right")

        slot = rect.width() / n
        bar_w = max(1.5, slot * 0.62)
        top = rect.top() + 12
        height = max(rect.height() - 14, 6.0)
        painter.setPen(Qt.NoPen)
        for i in range(displayed):
            vol = volumes[i]
            if vol <= 0:
                continue
            h = height * (vol / max_vol)
            x = rect.left() + slot * (i + 0.5) - bar_w / 2
            painter.fillRect(QRectF(x, rect.bottom() - h, bar_w, h),
                             theme.qcolor(colors[i], 200))


class KLineChart(ChartBase):
    """日 K 线 + 成交量 + MA5/MA10。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._df = None
        self._title = "日K"
        self._subtitle = "MA5 / MA10"
        self.setMinimumHeight(220)

    def set_data(self, df, title: str = "") -> None:
        self._df = df
        if title:
            self._title = title
        self.update()

    def paintEvent(self, event):
        painter = self._painter()
        self._draw_header(painter)
        plot = self._plot
        if self._df is None or len(self._df) == 0:
            _text(painter, plot.center().x(), plot.center().y(), "没有 K 线数据",
                  theme.TEXT_MUTED, 10, align="center")
            return
        df = self._df.tail(60)
        n = len(df)
        highs = df["High"].astype(float).tolist()
        lows = df["Low"].astype(float).tolist()
        opens = df["Open"].astype(float).tolist()
        closes = df["Close"].astype(float).tolist()
        volumes = df["Volume"].astype(float).tolist()

        low, high = min(lows), max(highs)
        pad = (high - low) * 0.08 or max(0.01, high * 0.002)
        low -= pad
        high += pad
        ticks = _nice_ticks(low, high, 4)

        price_plot = QRectF(plot.left(), plot.top(), plot.width(), plot.height() * 0.74)
        vol_plot = QRectF(plot.left(), plot.top() + plot.height() * 0.78,
                          plot.width(), plot.height() * 0.20)
        self._plot = price_plot   # 供网格/十字光标使用

        x_labels = []
        step = max(1, n // 7)
        for i in range(0, n, step):
            label = df.index[i].strftime("%m-%d")
            x_labels.append(((i + 0.5) / n, label))

        # 网格（价格区）
        painter.setPen(_pen(theme.GRID, 1))
        for value in ticks:
            y = price_plot.bottom() - (value - low) / (high - low) * price_plot.height()
            painter.drawLine(QPointF(price_plot.left(), y),
                             QPointF(price_plot.right(), y))
            _text(painter, price_plot.left() - 6, y + 3.5, f"{value:.2f}",
                  theme.TEXT_MUTED, 9, align="right")
        for frac, label in x_labels:
            x = price_plot.left() + frac * price_plot.width()
            painter.setPen(_pen(theme.GRID, 1, dashed=True, alpha=150))
            painter.drawLine(QPointF(x, price_plot.top()),
                             QPointF(x, vol_plot.bottom()))
            _text(painter, x, vol_plot.bottom() + 14, label,
                  theme.TEXT_MUTED, 9, align="center")

        slot = price_plot.width() / n
        body_width = max(2.0, slot * 0.62)

        def x_of(i):
            return price_plot.left() + (i + 0.5) * slot

        def y_of(value):
            return price_plot.bottom() - (value - low) / (high - low) * price_plot.height()

        # 蜡烛
        for i in range(n):
            up = closes[i] >= opens[i]
            color = theme.UP if up else theme.DOWN
            x = x_of(i)
            painter.setPen(_pen(color, 1))
            painter.drawLine(QPointF(x, y_of(highs[i])), QPointF(x, y_of(lows[i])))
            top = y_of(max(opens[i], closes[i]))
            bottom = y_of(min(opens[i], closes[i]))
            if bottom - top < 1.0:
                bottom = top + 1.0
            painter.setBrush(QBrush(theme.qcolor(color)))
            painter.setPen(_pen(color, 1))
            painter.drawRect(QRectF(x - body_width / 2, top, body_width, bottom - top))

        # 均线（先清空画刷，否则开放路径会被填充成色块）
        painter.setBrush(Qt.NoBrush)
        close_series = df["Close"].astype(float)
        for window, color in ((5, theme.GOLD), (10, theme.ACCENT)):
            ma = close_series.rolling(window).mean()
            path = QPainterPath()
            started = False
            for i, value in enumerate(ma.tolist()):
                if value is None or (isinstance(value, float) and math.isnan(value)):
                    continue
                point = QPointF(x_of(i), y_of(value))
                if not started:
                    path.moveTo(point)
                    started = True
                else:
                    path.lineTo(point)
            painter.setPen(_pen(color, 1.1))
            painter.drawPath(path)

        # 成交量
        max_vol = max(volumes) or 1.0
        for i in range(n):
            up = closes[i] >= opens[i]
            color = theme.UP if up else theme.DOWN
            height = volumes[i] / max_vol * vol_plot.height()
            rect = QRectF(x_of(i) - body_width / 2, vol_plot.bottom() - height,
                          body_width, height)
            painter.fillRect(rect, theme.qcolor(color, 170))
        _text(painter, vol_plot.left() - 6, vol_plot.top() + 10,
              f"{max_vol:,.0f}", theme.TEXT_MUTED, 8, align="right")

        # 最新收盘参考线
        last_close = closes[-1]
        up_day = closes[-1] >= opens[-1]
        color = theme.UP if up_day else theme.DOWN
        y_last = y_of(last_close)
        painter.setPen(_pen(color, 1, dashed=True, alpha=160))
        painter.drawLine(QPointF(price_plot.left(), y_last),
                         QPointF(price_plot.right(), y_last))
        painter.setBrush(QBrush(theme.qcolor(color)))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(price_plot.right() + 3, y_last - 8, 52, 16), 3, 3)
        _text(painter, price_plot.right() + 29, y_last + 4, f"{last_close:.2f}",
              "#FFFFFF", 9, True, align="center")

        def label_at(x, y):
            idx = int((x - price_plot.left()) / slot)
            idx = min(max(idx, 0), n - 1)
            date = df.index[idx].strftime("%Y-%m-%d")
            price = high - (y - price_plot.top()) / max(price_plot.height(), 1) * (high - low)
            return (f"{date}  O{opens[idx]:.2f} H{highs[idx]:.2f} "
                    f"L{lows[idx]:.2f} C{closes[idx]:.2f}")

        self._draw_crosshair(painter, label_at=label_at)


class Sparkline(QWidget):
    """迷你走势（大盘/资产曲线用）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._values: List[float] = []
        self._color = theme.GOLD
        self.setMinimumHeight(30)
        self.setMaximumHeight(34)

    def set_data(self, values: Sequence[float], color: str = theme.GOLD) -> None:
        self._values = list(values)
        self._color = color
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), Qt.transparent)
        if len(self._values) < 2:
            return
        rect = self.rect().adjusted(1, 2, -1, -2)
        low, high = min(self._values), max(self._values)
        span = high - low or 1.0
        path = QPainterPath()
        for i, value in enumerate(self._values):
            x = rect.left() + i / (len(self._values) - 1) * rect.width()
            y = rect.bottom() - (value - low) / span * rect.height()
            if i == 0:
                path.moveTo(QPointF(x, y))
            else:
                path.lineTo(QPointF(x, y))
        painter.setPen(_pen(self._color, 1.2))
        painter.drawPath(path)
