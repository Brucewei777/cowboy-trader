import tkinter as tk
import random
from datetime import datetime
from decimal import Decimal
import numpy as np
from PySide6.QtCore import QTimer
from scipy.stats import pareto
import pandas as pd
import akshare as ak
from _cffi_backend import typeof
from pandas import DataFrame, Timestamp
from decimal import Decimal

from MainUI import MatplotlibCanvas
from Tools import UtilTools


def show_tk_path():
    root = tk.Tk()
    print("Tcl 路径:", root.tk.exprstring('$tcl_library'))
    print("Tk 路径:", root.tk.exprstring('$tk_library'))
    root.destroy()


def test_sorted_collection():
    my_dict = {'banana': 3, 'apple': 2, 'pear': 4}
    sorted_dict = dict(sorted(my_dict.items()))  # 根据键排序后重新构建字典
    print(sorted_dict)

def test_to_date():
    datetime = '2025-12-12 09:48:00'
    print(pd.to_datetime(datetime))

def draw_lines():
    x = [1, 2, 3]
    y = np.array([[1, 2], [3, 4], [5, 6]])
    intraday_canvas = MatplotlibCanvas()
    ax = intraday_canvas.figure.subplots()
    ax.clear()
    ax.plot(x,y ,label='价格', color='blue')

def test_loop():
    for i in range(1, 6):
        print(str(i))

def test_dataframe():
    data = DataFrame()
    data = {[0,1,2],['item',30,300],['value',20,200]}
    print(data)

def test_trading_model():
    _input = []

def download_stock_price():


    # ==================== 参数设置 ====================
    stock_code = "600778"           # 贵州茅台（示例），改成你想要的股票代码（不带后缀）
    start_date = "20200101"         # 开始日期（YYYYMMDD格式）
    end_date   = "20261231"         # 结束日期（可写未来日期，会自动截止到最新）
    # =================================================

    # 获取日频率前复权K线数据（最常用）
    df = ak.stock_zh_a_hist(
        symbol=stock_code,
        period="daily",             # daily / weekly / monthly
        adjust="qfq"                # qfq=前复权  hfq=后复权  ""=不复权
    )

    df = df.tail(60)

    df['日期'] = pd.to_datetime(df['日期'])
    df = df.set_index('日期')
    df = df.rename(columns={'开盘': 'Open', '收盘': 'Close', '最高': 'High', '最低': 'Low', '成交量': 'Volume'})
    # 字段说明（常见列）
    # 日期 / 开盘 / 收盘 / 最高 / 最低 / 成交量 / 成交额 / 振幅 / 涨跌幅 / 涨跌额 / 换手率

    print(df.head())

    # 保存为 pickle 文件（推荐使用压缩，文件更小）
    df.to_pickle("original_data.pkl")  # 或不加 compression 也行

    print("数据已保存到 original_data.pkl")

    df_loaded = pd.read_pickle("original_data.pkl")




if __name__ == "__main__":
    #test_dataframe()
    # items = [{'1':1},{'2':2},{'3':3}] #数字越大代表越激进
    # weights = [0.1, 0.2, 0.7]  # 对应概率，总和为1
    # risk_f = random.choices(items, weights=weights, k=1)[0]
    # print(risk_f)

    # now = pd.Timestamp.now()
    # today = datetime.today().date()
    # nine_am = datetime(today.year, today.month, today.day, 9, 30)
    # time_difference = nine_am - now
    #
    # result = now + time_difference
    # print(result)
    # d = {'col1': ['2025-12-17 00:00:00','2025-12-18 00:00:00'], 'col2': [3, 4]}
    # df = pd.DataFrame(data=d)
    # print(df['col1'].values[0])
    # df.index = pd.to_datetime(df['col1'])
    # latest_time = df.index.max()
    # today = datetime.today()
    # print( datetime(today.year, today.month, today.day)-latest_time)
    # time = Timestamp('2025-12-29 00:00:00')
    # midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    # print(time != midnight)
    # result = np.random.normal(0,0.33)
    # index = Decimal('7.22')
    # if (index-index)/index >0.08:
    #     print('OK')
    # fl = 7.189999999
    # print(f"{fl:.2f}")

    # a = Decimal('7.22')
    # b = a * Decimal('0.1')
    # c = 0*a
    # print( f"{0*b:.2f}")
    # df_loaded = pd.read_pickle("original_data.pkl")
    # print(df_loaded.columns.tolist())
    # result = UtilTools.generate_dates(10,'2026-01-09')
    # print(result)
    print(pd.Timestamp.now().floor('min'))
    dt = datetime.strptime('2026-01-11 09:30:00', "%Y-%m-%d %H:%M:%S")
    print(dt)
    a = 7.5
    print(-a)