import csv
import os
import sys
import time
from datetime import datetime, timedelta

import pandas as pd
import matplotlib.pyplot as plt
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QLabel, QLineEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QFormLayout, QGroupBox, QMessageBox, QGridLayout
)
from PySide6.QtCore import Qt, QTimer
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import mplfinance as mpf
from matplotlib.gridspec import GridSpec
from matplotlib.ticker import MaxNLocator
import matplotlib.dates as mdates
from pandas import read_pickle
from pandas.core.interchange.dataframe_protocol import DataFrame
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from Tools import UtilTools

import pickle

from Market import ShareMarket



class MatplotlibCanvas(FigureCanvas):
    def __init__(self, parent=None, width=5, height=4, dpi=100):
        self.figure = Figure(figsize=(width, height), dpi=dpi)
        super().__init__(self.figure)
        self.setParent(parent)

class StockTraderUI(QMainWindow):
    def __init__(self):
        super().__init__()
        self.recent_kline: DataFrame
        self.setWindowTitle("操盘手V1.5")
        self.resize(1200, 900)


        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.refresh_data)  # 每到时间就调用 refresh_data
        self.start_time = None

        self.days_limit = 60 #该游戏的允许时间，超过该时间就结束游戏。
        self.day_index = 1 #游戏当前的天数。


        # 股票代码输入（默认沪深300示例：sh000300）
        self.stock_code = "600778"  # 可改为任意A股，如 sh600778（贵州茅台）

        # 初始化市场
        self.market = ShareMarket()
        self.time_span = 60 #（分钟）每天交易时间为60分钟

        # 主布局：左右分割
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)

        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)

        plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial Unicode MS', 'DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False  # 正常显示负号
        # ================== 左侧：图形区 ==================
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)

        # 上：日内分时图（折线）
        self.intraday_canvas = MatplotlibCanvas(self, width=12)
        left_layout.addWidget(self.intraday_canvas, stretch=1)
        self.ax = self.intraday_canvas.figure.subplots()

        # 下：K线图
        self.kline_canvas = MatplotlibCanvas(self,width=12)
        left_layout.addWidget(self.kline_canvas, stretch=2)
        gs = GridSpec(2, 1, height_ratios=[4, 1],hspace=0.0)
        self.main_ax = self.kline_canvas.figure.add_subplot(gs[0])
        self.vol_ax = self.kline_canvas.figure.add_subplot(gs[1], sharex=self.main_ax)
        self.vol_ax.tick_params(axis='x', rotation=0)
        plt.setp(self.main_ax.get_xticklabels(), visible=False)
        self.mc = mpf.make_marketcolors(up='red', down='green',
                                   edge='inherit', wick='inherit', volume='in')
        self.red_green_style = mpf.make_mpf_style(marketcolors=self.mc,rc={
            'volume.edgecolor': 'none',   # 移除成交量柱子边框
            'volume.facecolor': 'inherit' # 确保颜色继承
        })

        splitter.addWidget(left_widget)


        # ================== 右侧：信息与交互区 ==================
        right_widget = QWidget()
        right_widget.resize(100,50)
        #right_widget.setStyleSheet("background-color: #2E2E2E;") #背景色变成灰色
        right_layout = QVBoxLayout(right_widget)

        # 顶部：大盘指数 / 市场情绪 / 消息
        self.index_label = QLabel("大盘指数：--")
        self.index_label.setStyleSheet(
            "font-size: 12px; font-weight: bold; color: #B71C1C; padding: 2px 4px;")
        right_layout.addWidget(self.index_label)


        # 上：五档盘口
        order_book_group = QGroupBox("五档盘口")
        order_book_group.setFixedHeight(300)
        order_book_group.setFixedWidth(250)
        #order_book_group.resize(50,50)
        #order_book_group.setStyleSheet("background-color: #E6F0FA;")
        order_layout = QGridLayout(order_book_group)
        self.order_table = QTableWidget(10, 3)
        self.order_table.setHorizontalHeaderLabels(["档位", "价格", "数量（手）"])
        self.order_table.setColumnWidth(0,50)
        self.order_table.setColumnWidth(1,80)
        self.order_table.setColumnWidth(2,80)
        self.order_table.verticalHeader().setDefaultSectionSize(15)
        self.order_table.verticalHeader().setVisible(False)
        order_layout.addWidget(self.order_table)
        right_layout.addWidget(order_book_group, stretch=1)

        # 中：统计数据
        stats_group = QGroupBox("股票统计数据")
        stats_group.setFixedHeight(150)
        stats_group.setFixedWidth(250)
        stats_layout = QFormLayout(stats_group)
        self.stats_labels = {}
        stats_items = ["当前价", "涨跌额","涨跌幅", "成交量", "换手率", "市盈率", "最高", "最低", "开盘", "昨收"]
        for i in range(0,5):
            row1 = QHBoxLayout()

            label1 = QLabel("--")
            self.stats_labels[stats_items[2*i]] = label1
            row1.addWidget(QLabel(stats_items[2*i] + "："))
            row1.addWidget(label1)

            label = QLabel("--")
            self.stats_labels[stats_items[2*i+1]] = label
            row1.addWidget(QLabel(stats_items[2*i+1] + "："))
            row1.addWidget(label)
            stats_layout.addRow(row1)

        right_layout.addWidget(stats_group, stretch=1)

        port_group = QGroupBox("资产信息")
        port_group.setFixedHeight(120)
        port_group.setFixedWidth(250)
        port_layout = QFormLayout(port_group)
        self.port_info_labels = {}
        port_inf_items = ["现金","总资产","股票总量","可交易股票"]
        for i in range(0,len(port_inf_items)):
            row2 = QHBoxLayout()
            label3 = QLabel("--")
            self.port_info_labels[port_inf_items[i]] = label3
            row2.addWidget(QLabel(port_inf_items[i] + "："))
            row2.addWidget(label3)
            port_layout.addRow(row2)

        right_layout.addWidget(port_group, stretch=1)
        # 下：买卖交互
        trade_group = QGroupBox("买卖股票")
        trade_group.setFixedHeight(180)
        trade_group.setFixedWidth(250)
        trade_layout = QGridLayout(trade_group)
        trade_layout.addWidget(QLabel("价格："), 0, 0)
        self.price_edit = QLineEdit()
        trade_layout.addWidget(self.price_edit, 0, 1)
        trade_layout.addWidget(QLabel("数量（手）："), 1, 0)
        self.amount_edit = QLineEdit()
        trade_layout.addWidget(self.amount_edit, 1, 1)

        buy_btn = QPushButton("买入")
        buy_btn.setStyleSheet("""
            QPushButton {
                background-color: #42A5F5;
                color: white;
                border-radius: 10px;
                padding: 10px 20px;
                font-size: 14px;
                font-weight: bold;
                width: 50px;
            }
            QPushButton:hover {
                background-color: #1E88E5;
            }
            QPushButton:pressed {
                background-color: #1565C0;
                padding-top: 12px;
                padding-bottom: 8px;  /* 点击时垂直压缩，模拟下沉 */
            }
            QPushButton:disabled {
                background-color: #90CAF9;
                color: #BBDEFB;
            }
        """)
        buy_btn.setFixedWidth(100)
        buy_btn.clicked.connect(self.on_buy)

        sell_btn = QPushButton("卖出")
        sell_btn.setStyleSheet("""
            QPushButton {
                background-color: #42A5F5;
                color: white;
                border-radius: 10px;
                padding: 10px 20px;
                font-size: 14px;
                font-weight: bold;
                width: 50px;
            }
            QPushButton:hover {
                background-color: #1E88E5;
            }
            QPushButton:pressed {
                background-color: #1565C0;
                padding-top: 12px;
                padding-bottom: 8px;  /* 点击时垂直压缩，模拟下沉 */
            }
            QPushButton:disabled {
                background-color: #90CAF9;
                color: #BBDEFB;
            }
        """)
        sell_btn.setFixedWidth(100)
        sell_btn.clicked.connect(self.on_sell)
        trade_layout.addWidget(buy_btn, 2, 0)
        trade_layout.addWidget(sell_btn, 2, 1)

        self.start_btn = QPushButton("开始交易")
        self.start_btn.clicked.connect(self.on_start_market)
        self.start_btn.setStyleSheet("""
            QPushButton {
                background-color: #42A5F5;
                color: white;
                border-radius: 10px;
                padding: 10px 20px;
                font-size: 12px;
                font-weight: bold;
                width: 100px;
            }
            QPushButton:hover {
                background-color: #1E88E5;
            }
            QPushButton:pressed {
                background-color: #1565C0;
                padding-top: 12px;
                padding-bottom: 8px;  /* 点击时垂直压缩，模拟下沉 */
            }
            QPushButton:disabled {
                background-color: #90CAF9;
                color: #BBDEFB;
            }
        """)


        self.next_day_btn = QPushButton("下个交易日")
        # self.next_day_btn.clicked.connect(self.next_day_market)
        # self.next_day_btn.setStyleSheet("""
        #     QPushButton {
        #         background-color: #42A5F5;
        #         color: white;
        #         border-radius: 10px;
        #         padding: 10px 20px;
        #         font-size: 12px;
        #         font-weight: bold;
        #         width: 100px;
        #     }
        #     QPushButton:hover {
        #         background-color: #1E88E5;
        #     }
        #     QPushButton:pressed {
        #         background-color: #1565C0;
        #         padding-top: 12px;
        #         padding-bottom: 8px;  /* 点击时垂直压缩，模拟下沉 */
        #     }
        #     QPushButton:disabled {
        #         background-color: #90CAF9;
        #         color: #BBDEFB;
        #     }
        # """)

        trade_layout.addWidget(self.start_btn,3,0)
        #trade_layout.addWidget(self.next_day_btn,3,1)
        right_layout.addWidget(trade_group, stretch=1)

        splitter.addWidget(right_widget)
        splitter.setSizes([800, 200])  # 左右比例

        # # 顶部输入股票代码并刷新
        # top_bar = QHBoxLayout()
        # top_bar.addWidget(QLabel("股票代码："))
        # self.code_input = QLineEdit("sh600778")
        # top_bar.addWidget(self.code_input)
        # refresh_btn = QPushButton("刷新数据")
        # refresh_btn.clicked.connect(self.refresh_data)
        # top_bar.addWidget(refresh_btn)
        # top_bar.addStretch()
        # main_layout.addLayout(top_bar, stretch=1)
        # 初始加载数据（只画图，不推进行情；行情从点「开始交易」后开始）
        self._initialize_data()
        self.market.date_index = 0
        self.refresh_data(run_market=False)

    def _initialize_data(self):
        data = self.market.load_trans_data()
        if data is None:
            fallback = 'running_data.pkl'
            if not os.path.exists(fallback):
                raise FileNotFoundError(f"找不到历史行情文件 {self.market.config.history_file} / {fallback}")
            data = pd.read_pickle(fallback)
        self.recent_kline = data.rename(columns={
            '开盘': 'Open', '收盘': 'Close', '最高': 'High', '最低': 'Low', '成交量': 'Volume'})

        # 绘制K线图（最近60天）
        float_cols = self.recent_kline.select_dtypes(include='float64').columns
        for col in float_cols:
            self.recent_kline[col] = self.recent_kline[col].apply(lambda x: UtilTools.to_decimal_rounded(x, '0.00'))

        _close_price = Decimal(self.recent_kline.iloc[-1]['Close'])
        self.market.build_market(_close_price)
        self.time_span = self.market.engine.time_span

        # latest_time =  self.recent_kline.index.max()
        # today = datetime.today()
        # time_diff = datetime(today.year, today.month, today.day)- timedelta(days=1)-latest_time
        # self.recent_kline.index = self.recent_kline.index + time_diff

        #开市
        #self.refresh_timer.start(1000)# 单位：毫秒，30000 = 30秒

    def save_to_pickle(self, data: DataFrame, filename='running_data.pkl'):
        """
        将数据保存到 pickle 文件
        :param data: 要保存的数据（可以是 List[Dict] 或其他可序列化对象）
        :param filename: 文件名
        """
        data.to_pickle(filename)
        print(f"数据已保存到 {filename}")

    def _update_index_label(self):
        """刷新顶部大盘指数 / 情绪 / 消息。"""
        idx = self.market.index
        news = self.market.news
        text = (f"大盘 {idx.level:.2f}  {idx.day_change_pct:+.2f}%"
                f"    情绪 {self.market.sentiment:+.2f}")
        if news:
            text += f"    [{news['text']}]"
        self.index_label.setText(text)
        color = "#C62828" if idx.day_change_pct >= 0 else "#2E7D32"
        self.index_label.setStyleSheet(
            f"font-size: 12px; font-weight: bold; color: {color}; padding: 2px 4px;")

    def _update_kline(self):

        new_date = self.recent_kline.index[-1]
        #midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        midnight = datetime.strptime(self.market.date_array[self.market.date_index], '%Y-%m-%d')
        # 格式化成字符串
        time_str = midnight.strftime('%Y-%m-%d %H:%M:%S')
        if new_date != midnight:
            new_row = pd.DataFrame([{
                '股票代码': self.market.config.symbol,
                'Open': self.market.engine.intraday_kline['Open'],
                'Close': self.market.engine.intraday_kline['Close'],
                'High': self.market.engine.intraday_kline['High'],
                'Low': self.market.engine.intraday_kline['Low'],
                'Volume': self.market.engine.intraday_kline['Volume'],
                '成交额': self.market.engine.intraday_kline['成交额'],
                '振幅': self.market.engine.intraday_kline['振幅'],
                '涨跌幅': self.market.engine.intraday_kline['涨跌幅'],
                '涨跌额': self.market.engine.intraday_kline['涨跌额'],
                '换手率': self.market.engine.intraday_kline['换手率']
            }],index=[midnight])

            self.recent_kline = pd.concat([self.recent_kline, new_row])


        else:
            self.recent_kline.loc[self.recent_kline.index[-1], 'Open'] = float(self.market.engine.intraday_kline['Open'])
            self.recent_kline.loc[self.recent_kline.index[-1], 'Close'] = float(self.market.engine.intraday_kline['Close'])
            self.recent_kline.loc[self.recent_kline.index[-1], 'High'] = float(self.market.engine.intraday_kline['High'])
            self.recent_kline.loc[self.recent_kline.index[-1], 'Low'] = float(self.market.engine.intraday_kline['Low'])
            self.recent_kline.loc[self.recent_kline.index[-1], 'Volume'] = float(self.market.engine.intraday_kline['Volume'])
            self.recent_kline.loc[self.recent_kline.index[-1], '成交额'] = float(self.market.engine.intraday_kline['成交额'])
            self.recent_kline.loc[self.recent_kline.index[-1], '振幅'] = float(self.market.engine.intraday_kline['振幅'])
            self.recent_kline.loc[self.recent_kline.index[-1], '涨跌幅'] = float(self.market.engine.intraday_kline['涨跌幅'])
            self.recent_kline.loc[self.recent_kline.index[-1], '涨跌额'] = float(self.market.engine.intraday_kline['涨跌额'])
            self.recent_kline.loc[self.recent_kline.index[-1], '换手率'] = float(self.market.engine.intraday_kline['换手率'])

        #将DataFrame里的价格进行转换，从Decimal转成float
        for col in ["Open","Close","High","Low","成交额","振幅","涨跌幅","涨跌额","换手率"]:
            self.recent_kline[col] = self.recent_kline[col].astype(float)


    def refresh_data(self, run_market: bool = True):
        if self.market.engine is None:
            return
        engine = self.market.engine
        if run_market:
            self.market.run_market()
        self._update_index_label()
        code = 'sh' + self.market.config.symbol
        self.stock_code = code

        try:
            # 1. 日内分时数据
            intraday_df = engine.get_intra_day_price()
            intraday_df['day'] = pd.to_datetime(intraday_df['day'])
            intraday_df = intraday_df.set_index('day')

            today = pd.Timestamp.now().normalize()  # 今天00:00
            df_today = intraday_df[intraday_df.index.date == today.date()]

            # 绘制分时折线图（时间轴使用模拟交易时间 9:30 起）
            self.ax.clear()
            self.ax.plot(df_today.index, df_today['close'], label='价格', color='blue', linewidth=0.8)
            self.ax.yaxis.set_major_locator(MaxNLocator(nbins=8, integer=True))
            _start_time = engine.sim_start or datetime(today.year, today.month, today.day, 9, 30)
            _end_time = engine.sim_end or (_start_time + timedelta(minutes=engine.trade_minutes))
            self.ax.set_xlim(_start_time, _end_time)

            self.ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
            self.ax.set_title(f"{code} 日内分时图")
            self.ax.legend()
            self.ax.grid(True,color='gray',       # 颜色：灰色（或 '#888888'、'lightgray' 等）
                         linestyle='--',     # 线型：虚线（推荐，比实线更柔和）
                         linewidth=0.5,      # 线宽：变细（0.5~0.8 推荐，默认是1.0左右）
                         alpha=0.8)
            self.intraday_canvas.draw()

            # 2. K线数据（日K，可改为60分钟K）
            #self.market.run_market(self.engine)
            # 创建新的主轴（mplfinance 会自动处理 volume 的子轴）
            self._update_kline()
            self.main_ax.clear()
            self.vol_ax.clear()
            self.main_ax.grid(True, axis='y', linestyle='--', linewidth=0.7, alpha=0.7, color='gray')

            # 下图（成交量）水平网格
            self.vol_ax.grid(True, axis='y', linestyle='--', linewidth=0.7, alpha=0.7, color='gray')


            mpf.plot(self.recent_kline, type='candle', style=self.red_green_style, ax=self.main_ax, volume=self.vol_ax, datetime_format='%m-%d',ylabel='价格', ylabel_lower='成交量')
            # 手动设置 Figure 标题（整个图的标题）
            #self.kline_canvas.figure.suptitle(f"{code} K线图", fontsize=14, fontweight='bold')
            self.kline_canvas.draw()

            # 3. 五档盘口 + 统计数据（实时快照）
            snapshot = engine.get_snapshot()
            if not snapshot.empty:
                # 五档买盘（bid）和卖盘（ask）
                self.order_table.setRowCount(10)
                for i in range(1, 6):
                    buy_price_item = f"buy_{i}"
                    buy_vol_item = f"buy_{i}_vol"
                    sell_price_item = f"sell_{i}"
                    sell_vol_item = f"sell_{i}_vol"

                    buy_price = snapshot[snapshot['item'] == buy_price_item]['value'].iloc[0] if not snapshot[snapshot['item'] == buy_price_item].empty else "--"
                    buy_vol = snapshot[snapshot['item'] == buy_vol_item]['value'].iloc[0] if not snapshot[snapshot['item'] == buy_vol_item].empty else "--"
                    sell_price = snapshot[snapshot['item'] == sell_price_item]['value'].iloc[0] if not snapshot[snapshot['item'] == sell_price_item].empty else "--"
                    sell_vol = snapshot[snapshot['item'] == sell_vol_item]['value'].iloc[0] if not snapshot[snapshot['item'] == sell_vol_item].empty else "--"

                    # 买盘行
                    self.order_table.setItem(4+i, 0, QTableWidgetItem(f"买{i}"))
                    self.order_table.setItem(4+i, 1, QTableWidgetItem(f"{buy_price}"))
                    self.order_table.setItem(4+i, 2, QTableWidgetItem(f"{buy_vol}"))
                    # 卖盘行
                    self.order_table.setItem(5-i, 0, QTableWidgetItem(f"卖{i}"))
                    self.order_table.setItem(5-i, 1, QTableWidgetItem(f"{sell_price}"))
                    self.order_table.setItem(5-i, 2, QTableWidgetItem(f"{sell_vol}"))

            # 统计数据不依赖订单簿是否有挂单（旧版放在 if 里，开盘时整个面板都是 --）
            kline = engine.intraday_kline
            self.stats_labels["当前价"].setText(str(engine.current_price))
            self.stats_labels["开盘"].setText(str(engine.open_price))
            self.stats_labels["昨收"].setText(str(engine.close_price))
            self.stats_labels["最高"].setText(str(engine.high_price))
            self.stats_labels["最低"].setText(str(engine.low_price))
            self.stats_labels["涨跌额"].setText(f"{kline['涨跌额']:.2f}")
            self.stats_labels["涨跌幅"].setText(f"{kline['涨跌幅']:.2f}%")
            self.stats_labels["成交量"].setText(f"{kline['Volume']:.0f}")
            self.stats_labels["换手率"].setText(f"{kline['换手率']:.2f}%")

            #刷新资产信息"现金","总资产","股票总量","可交易股票"
            master = self.market.master_account
            self.port_info_labels["现金"].setText(f"{master.cash:.2f}")
            self.port_info_labels["总资产"].setText(f"{master.get_portfolio_value(engine.current_price):.2f}")
            self.port_info_labels["股票总量"].setText(str(master.total_stocks))
            self.port_info_labels["可交易股票"].setText(str(master.tradable_stocks))

            if self.start_time is not None:
                time_diff = abs(datetime.now() - self.start_time)
                if time_diff >= timedelta(minutes=self.time_span):
                    # 当天交易结束
                    self.refresh_timer.stop()
                    self.market.close_market()
                    self.start_btn.setEnabled(True)
                    self.start_time = None
                    if self.market.date_index + 1 >= len(self.market.date_array):
                        self._game_over()
                        return
                    self.market.date_index += 1
                    close_price = self.market.engine.current_price
                    self.market.build_market(close_price)
                    self.time_span = self.market.engine.time_span

        except Exception as e:
            QMessageBox.critical(self, "错误", f"获取数据失败：{str(e)}")

    def _parse_order_input(self):
        """校验并解析价格/数量输入；非法输入返回 (None, None)，不再抛异常。"""
        price_text = self.price_edit.text().strip()
        amount_text = self.amount_edit.text().strip()
        try:
            price = Decimal(price_text).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        except (InvalidOperation, ValueError):
            return None, None
        if price <= 0:
            return None, None
        try:
            lots = int(amount_text)
        except (TypeError, ValueError):
            return None, None
        if lots <= 0:
            return None, None
        return price, lots

    def on_buy(self):
        if self.start_btn.isEnabled() or self.market.engine is None:
            return
        price, lots = self._parse_order_input()
        if price is None:
            QMessageBox.warning(self, "提示", "请输入有效的价格（元）和数量（手）")
            return
        if not self.market.master_account.buy(self.market.config.symbol, lots, price, self.market.engine):
            QMessageBox.warning(self, "提示", "买入失败：资金不足或价格非法")
        self.refresh_data()

    def on_sell(self):
        if self.start_btn.isEnabled() or self.market.engine is None:
            return
        price, lots = self._parse_order_input()
        if price is None:
            QMessageBox.warning(self, "提示", "请输入有效的价格（元）和数量（手）")
            return
        if not self.market.master_account.sell(self.market.config.symbol, lots, price, self.market.engine):
            QMessageBox.warning(self, "提示", "卖出失败：可卖持仓不足或价格非法")
        self.refresh_data()

    def _game_over(self):
        """30 个交易日的游戏结束，给出简单的成绩单。"""
        self.refresh_timer.stop()
        master = self.market.master_account
        price = self.market.engine.current_price if self.market.engine else self.market.config.open_price
        total = master.get_portfolio_value(price)
        initial = self.market.config.master_cash + self.market.config.master_stocks * self.market.config.open_price
        ret = (total - initial) / initial * 100 if initial else 0
        QMessageBox.information(
            self, "游戏结束",
            f"共完成 {len(self.market.date_array)} 个交易日\n"
            f"最新价：{price}\n总资产：{total:,.2f}\n收益率：{ret:+.2f}%")
        self.start_btn.setEnabled(False)


    def on_start_market(self):
        if self.market.engine is None:
            return
        self.market.engine.initialize_data()
        self.start_time = datetime.now()
        self.refresh_timer.start(800)
        self.start_btn.setEnabled(False)


    def next_day_market(self):
        #结束当天交易
        self.refresh_timer.stop()
        self.market.close_market()

        #开始下一天的交易
        self.market.date_index = self.market.date_index + 1

        self.refresh_timer.start()

    def closeEvent(self, event):
        """窗口关闭时保存：当日成交流水、K 线数据、完整存档。"""
        print("程序正在退出，保存数据...")
        try:
            trades = self.market.engine.trades if self.market.engine else []
            if trades:
                with open('data.csv', 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.DictWriter(f, fieldnames=list(trades[0].keys()))
                    writer.writeheader()
                    writer.writerows(trades)
                print(f"成交记录已写入 data.csv（{len(trades)} 条）")
            if self.recent_kline is not None:
                self.save_to_pickle(self.recent_kline)
            save_path = self.market.save()
            print(f"存档已保存：{save_path}")
        except Exception as e:
            print(f"保存失败: {e}")

        # 必须调用父类的 closeEvent
        super().closeEvent(event)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = StockTraderUI()
    window.show()
    sys.exit(app.exec())