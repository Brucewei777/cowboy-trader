import tkinter as tk
from tkinter import ttk
import akshare as ak
import pandas as pd
from threading import Thread
import time

class StockBidAskApp:
    def __init__(self, root):
        self.root = root
        self.root.title("股票盘口数据查询 - 使用AKShare")
        self.root.geometry("800x600")

        # 输入框：股票代码
        self.label_symbol = tk.Label(root, text="输入股票代码 (e.g., 000001 for 平安银行):")
        self.label_symbol.pack(pady=10)

        self.entry_symbol = tk.Entry(root, width=20)
        self.entry_symbol.pack()
        self.entry_symbol.insert(0, "000001")  # 默认值

        # 按钮：获取数据
        self.button_fetch = tk.Button(root, text="获取盘口数据", command=self.fetch_data)
        self.button_fetch.pack(pady=10)

        # 实时刷新复选框
        self.auto_refresh = tk.BooleanVar(value=False)
        self.check_refresh = tk.Checkbutton(root, text="自动刷新 (每5秒)", variable=self.auto_refresh, command=self.toggle_refresh)
        self.check_refresh.pack(pady=5)

        # 显示区域：Treeview表格
        self.tree = ttk.Treeview(root, columns=("项目", "值"), show="headings", height=20)
        self.tree.heading("项目", text="项目")
        self.tree.heading("值", text="值")
        self.tree.column("项目", width=200, anchor="center")
        self.tree.column("值", width=200, anchor="center")
        self.tree.pack(pady=10, fill=tk.BOTH, expand=True)

        # 状态标签
        self.label_status = tk.Label(root, text="就绪", fg="blue")
        self.label_status.pack(pady=5)

        # 刷新线程
        self.refresh_thread = None
        self.running = False

    def fetch_data(self):
        symbol = self.entry_symbol.get().strip()
        if not symbol:
            self.label_status.config(text="请输入股票代码！", fg="red")
            return

        self.label_status.config(text="正在获取数据...", fg="blue")
        try:
            df = ak.stock_bid_ask_em(symbol=symbol)
            self.display_data(df)
            self.label_status.config(text=f"数据获取成功: {symbol}", fg="green")
        except Exception as e:
            self.label_status.config(text=f"错误: {str(e)}", fg="red")

    def display_data(self, df: pd.DataFrame):
        # 清空Treeview
        for item in self.tree.get_children():
            self.tree.delete(item)

        # 插入数据（假设df有标准列：如 'name', 'value' 或直接键值对）
        # stock_bid_ask_em 返回类似 {'最新价': xx, '买一价': xx, '买一量': xx, ...}
        if isinstance(df, dict):
            for key, value in df.items():
                self.tree.insert("", "end", values=(key, value))
        elif isinstance(df, pd.DataFrame):
            for row in df.itertuples(index=True):
                self.tree.insert("", "end", values=(row[1], row[2]))
        else:
            self.tree.insert("", "end", values=("未知格式", str(df)))

    def toggle_refresh(self):
        if self.auto_refresh.get():
            self.running = True
            self.refresh_thread = Thread(target=self.auto_refresh_loop)
            self.refresh_thread.daemon = True
            self.refresh_thread.start()
            self.label_status.config(text="自动刷新已启用", fg="green")
        else:
            self.running = False
            self.label_status.config(text="自动刷新已停止", fg="blue")

    def auto_refresh_loop(self):
        while self.running:
            self.fetch_data()
            time.sleep(5)  # 每5秒刷新一次，注意频率限制避免被封IP

if __name__ == "__main__":
    root = tk.Tk()
    app = StockBidAskApp(root)
    root.mainloop()