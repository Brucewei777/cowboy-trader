import sys
import re
import pandas as pd
import akshare as ak
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.gridspec import GridSpec
from matplotlib.ticker import MaxNLocator
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QLabel, QLineEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QFormLayout, QGroupBox, QMessageBox, QGridLayout
)
from PySide6.QtCore import Qt
from datetime import time


class MatplotlibCanvas(FigureCanvas):
    def __init__(self, parent=None, width=5, height=4, dpi=100):
        self.figure = Figure(figsize=(width, height), dpi=dpi)
        super().__init__(self.figure)
        self.setParent(parent)


class StockTraderUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("股票交易UI - PySide6 + AKShare")
        self.resize(1400, 900)

        # 中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)

        # 左右分割
        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)

        # ================== 左侧：图形区 ==================
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)

        # 上：日内分时图
        self.intraday_canvas = MatplotlibCanvas(self)
        left_layout.addWidget(self.intraday_canvas, stretch=1)

        # 下：K线图
        self.kline_canvas = MatplotlibCanvas(self)
        left_layout.addWidget(self.kline_canvas, stretch=2)

        splitter.addWidget(left_widget)

        # ================== 右侧：信息与交互区 ==================
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)

        # 上：五档盘口（简化版，使用最新价占位）
        order_book_group = QGroupBox("盘口参考")
        order_layout = QGridLayout(order_book_group)
        self.order_table = QTableWidget(5, 3)
        self.order_table.setHorizontalHeaderLabels(["档位", "买盘(价/量)", "卖盘(价/量)"])
        self.order_table.verticalHeader().setVisible(False)
        self.order_table.horizontalHeader().setStretchLastSection(True)
        order_layout.addWidget(self.order_table)
        right_layout.addWidget(order_book_group, stretch=1)

        # 中：统计数据
        stats_group = QGroupBox("股票统计数据")
        stats_layout = QFormLayout(stats_group)
        self.stats_labels = {}
        stats_items = ["当前价", "涨跌幅", "成交量", "换手率", "市盈率", "最高", "最低", "开盘", "昨收"]
        for item in stats_items:
            label = QLabel("--")
            self.stats_labels[item] = label
            stats_layout.addRow(item + "：", label)
        right_layout.addWidget(stats_group, stretch=1)

        # 下：买卖交互
        trade_group = QGroupBox("买卖股票（模拟）")
        trade_layout = QGridLayout(trade_group)
        trade_layout.addWidget(QLabel("价格："), 0, 0)
        self.price_edit = QLineEdit()
        trade_layout.addWidget(self.price_edit, 0, 1)
        trade_layout.addWidget(QLabel("数量："), 1, 0)
        self.amount_edit = QLineEdit()
        trade_layout.addWidget(self.amount_edit, 1, 1)

        buy_btn = QPushButton("买入")
        sell_btn = QPushButton("卖出")
        buy_btn.clicked.connect(self.on_buy)
        sell_btn.clicked.connect(self.on_sell)
        trade_layout.addWidget(buy_btn, 2, 0)
        trade_layout.addWidget(sell_btn, 2, 1)

        right_layout.addWidget(trade_group, stretch=1)

        splitter.addWidget(right_widget)
        splitter.setSizes([800, 600])

        # 顶部输入栏
        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("股票代码："))
        self.code_input = QLineEdit("600519")
        top_bar.addWidget(self.code_input)
        refresh_btn = QPushButton("刷新数据")
        refresh_btn.clicked.connect(self.refresh_data)
        top_bar.addWidget(refresh_btn)
        top_bar.addStretch()
        main_layout.addLayout(top_bar)

        # 初始加载
        self.refresh_data()

    def refresh_data(self):
        code = self.code_input.text().strip().upper()
        if not code:
            QMessageBox.warning(self, "提示", "请输入股票代码")
            return

        try:
            # 提取纯6位数字代码
            match = re.search(r'\d{6}', code)
            if not match:
                raise ValueError("股票代码格式无效")
            pure_code = match.group(0)

            # ================== 实时行情 + 统计（稳定接口）==================
            spot_df = ak.stock_zh_a_spot_em()
            stock_row = spot_df[spot_df['代码'] == pure_code]
            if stock_row.empty:
                raise ValueError("未找到该股票")

            row = stock_row.iloc[0]
            stats_map = {
                "当前价": row.get('最新价', '--'),
                "涨跌幅": f"{row.get('涨跌幅', '--')}%",
                "成交量": row.get('成交量', '--'),
                "换手率": f"{row.get('换手', '--')}%",
                "市盈率": row.get('市盈率-动态', '--'),
                "最高": row.get('最高', '--'),
                "最低": row.get('最低', '--'),
                "开盘": row.get('今开', '--'),
                "昨收": row.get('昨收', '--'),
            }
            for key, label in self.stats_labels.items():
                label.setText(str(stats_map.get(key, '--')))

            # 盘口参考（用最新价模拟）
            latest_price = row.get('最新价', '--')
            volume = row.get('成交量', '--')
            self.order_table.setRowCount(5)
            for i in range(5):
                self.order_table.setItem(i, 0, QTableWidgetItem(f"档{i+1}"))
                self.order_table.setItem(i, 1, QTableWidgetItem(f"{latest_price}/{volume}"))
                self.order_table.setItem(i, 2, QTableWidgetItem(f"{latest_price}/{volume}"))

            # ================== 日内分时图 ==================
            intraday_df = ak.stock_zh_a_minute(symbol=code, period="1")
            if intraday_df is not None and not intraday_df.empty:
                time_col = 'day' if 'day' in intraday_df.columns else 'time'
                intraday_df[time_col] = pd.to_datetime(intraday_df[time_col])
                intraday_df = intraday_df.set_index(time_col)

                # 只取当天
                today = pd.Timestamp.now().normalize().date()
                intraday_df = intraday_df[intraday_df.index.date == today]

                if not intraday_df.empty:
                    ax = self.intraday_canvas.figure.subplots()
                    ax.clear()

                    # 分离上午下午，断开午休连接线
                    morning = intraday_df[intraday_df.index.time < time(13, 0)]
                    afternoon = intraday_df[intraday_df.index.time >= time(13, 0)]

                    ax.plot(morning.index, morning['price'], color='blue', linewidth=1.5)
                    ax.plot(afternoon.index, afternoon['price'], color='blue', linewidth=1.5)

                    # 午休背景
                    if not morning.empty and not afternoon.empty:
                        ax.axvspan(morning.index[-1], afternoon.index[0], color='gray', alpha=0.1, label='午间休市')

                    # X/Y轴美化
                    ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
                    ax.xaxis.set_major_locator(mdates.HourLocator(interval=1))
                    ax.xaxis.set_minor_locator(mdates.MinuteLocator(interval=30))
                    ax.yaxis.set_major_locator(MaxNLocator(nbins=8))

                    ax.set_title(f"{code} 当日分时图")
                    ax.set_ylabel("价格")
                    ax.grid(True, alpha=0.3, linestyle='--')
                    ax.legend(loc='upper left')

                    self.intraday_canvas.draw()

            # ================== K线图 ==================
            kline_df = ak.stock_zh_a_hist(symbol=pure_code, period="daily", adjust="")
            if kline_df is not None and not kline_df.empty:
                kline_df['日期'] = pd.to_datetime(kline_df['日期'])
                kline_df = kline_df.set_index('日期')
                kline_df = kline_df.rename(columns={
                    '开盘': 'Open', '收盘': 'Close', '最高': 'High',
                    '最低': 'Low', '成交量': 'Volume'
                })
                recent_kline = kline_df.tail(60)

                self.kline_canvas.figure.clear()
                gs = GridSpec(2, 1, height_ratios=[4, 1])
                main_ax = self.kline_canvas.figure.add_subplot(gs[0])
                vol_ax = self.kline_canvas.figure.add_subplot(gs[1], sharex=main_ax)

                plt.setp(main_ax.get_xticklabels(), visible=False)

                import mplfinance as mpf
                mpf.plot(recent_kline, type='candle', style='yahoo',
                         ax=main_ax, volume=vol_ax, ylabel='价格')

                self.kline_canvas.figure.suptitle(f"{code} K线图 (最近60天)", fontsize=14)
                self.kline_canvas.draw()

        except Exception as e:
            QMessageBox.critical(self, "数据加载失败", f"错误：{str(e)}\n建议检查代码或网络")

    def on_buy(self):
        price = self.price_edit.text().strip()
        amount = self.amount_edit.text().strip()
        if price and amount:
            QMessageBox.information(self, "模拟成交", f"买入 {amount} 股 @ {price}")
        else:
            QMessageBox.warning(self, "提示", "请填写价格和数量")

    def on_sell(self):
        price = self.price_edit.text().strip()
        amount = self.amount_edit.text().strip()
        if price and amount:
            QMessageBox.information(self, "模拟成交", f"卖出 {amount} 股 @ {price}")
        else:
            QMessageBox.warning(self, "提示", "请填写价格和数量")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = StockTraderUI()
    window.show()
    sys.exit(app.exec())