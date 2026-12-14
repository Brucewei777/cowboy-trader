# -*- coding: utf-8 -*-
import akshare as ak
import pandas as pd
import mplfinance as mpf
import matplotlib.pyplot as plt

# 设置中文字体（避免乱码）
plt.rcParams['font.sans-serif'] = ['SimHei', 'Arial Unicode MS', 'Microsoft YaHei']
plt.rcParams['axes.unicode_minus'] = False

# 输入股票代码（A股格式：sh600519 或 sz000001）
symbol = "600519"  # 贵州茅台
# 或美股测试：symbol = "000001" 等，但AKShare主要强在国内数据

# 获取历史数据（日K）
data = ak.stock_zh_a_hist(symbol=symbol, period="daily", start_date="20240101", end_date="20251220", adjust="qfq")  # qfq: 前复权

# 重命名列以匹配mplfinance要求
data = data.rename(columns={
    '日期': 'Date',
    '开盘': 'Open',
    '收盘': 'Close',
    '最高': 'High',
    '最低': 'Low',
    '成交量': 'Volume'
})
data['Date'] = pd.to_datetime(data['Date'])
data = data.set_index('Date')

if data.empty:
    print("无法获取数据，请检查代码")
else:
    # 自定义风格（红涨绿跌）
    my_style = mpf.make_mpf_style(base_mpf_style='yahoo', mavcolors=['blue', 'orange', 'purple'])

    # 添加均线
    add_plots = [
        mpf.make_addplot(data['Close'].rolling(5).mean(), color='blue', label='MA5'),
        mpf.make_addplot(data['Close'].rolling(20).mean(), color='orange', label='MA20'),
        mpf.make_addplot(data['Close'].rolling(60).mean(), color='purple', label='MA60')
    ]

    # 绘制K线图
    mpf.plot(
        data,
        type='candle',
        style=my_style,
        title=f"{symbol.upper()} K线图",
        ylabel='价格',
        volume=True,
        addplot=add_plots,
        figsize=(12, 8),
        show_nontrading=False
    )
    mpf.show()