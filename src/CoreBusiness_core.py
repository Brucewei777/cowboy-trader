import tkinter as tk
from tkinter import ttk
from tkinter import messagebox
import yfinance as yf
import mplfinance as mpf
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import pandas as pd
import datetime
import threading
import time

from DealMaker import StockMatchingEngine

# Polygon client - API key is pre-configured in the environment
# client = RESTClient()

# Simulated user portfolio
portfolio = {
    'cash': 10000.0,  # Starting cash
    'stocks': {}      # Stock holdings: {'symbol': quantity}
}

# Function to fetch current price
def get_current_price(symbol):
    try:
        #snapshot = client.get_snapshot(symbol)
        #return snapshot.ticker.last_trade.p
        return None
    except Exception as e:
        print(f"Error fetching current price: {e}")
        return None

# Function to fetch historical data (last 30 days, daily)
def get_historical_data(symbol):
    to_date = datetime.date.today()
    from_date = to_date - datetime.timedelta(days=30)
    try:
        #aggs = client.get_aggs(symbol, 1, "day", from_date, to_date)
        aggs = {'timestamp': ['2025-12-12', '2025-12-13', '2025-12-14', '2025-12-15'],'close': [11.3, 12.3, 13.3, 12.5]}
        df = pd.DataFrame(aggs)
        #df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        #df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        return df
    except Exception as e:
        print(f"Error fetching historical data: {e}")
        return pd.DataFrame()

# Function to fetch intraday data (today, minute bars)
def get_intraday_data(symbol):
    today = datetime.date.today()
    try:
        #aggs = client.get_aggs(symbol, 1, "minute", today, today)
        #df = pd.DataFrame(aggs)
        #df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        return pd.DataFrame()
    except Exception as e:
        print(f"Error fetching intraday data: {e}")
        return pd.DataFrame()

# GUI Class
class StockTradingApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Stock Trading Simulator")
        self.root.geometry("800x600")

        # Symbol entry
        tk.Label(root, text="Stock Symbol (e.g., AAPL):").pack(pady=5)
        self.symbol_entry = tk.Entry(root)
        self.symbol_entry.pack()

        # Load button
        tk.Button(root, text="Load Stock Data", command=self.load_data).pack(pady=5)

        # Price display
        self.price_label = tk.Label(root, text="Current Price: N/A")
        self.price_label.pack(pady=5)

        # Buy/Sell frame
        self.trade_frame = tk.Frame(root)
        self.trade_frame.pack(pady=10)

        tk.Label(self.trade_frame, text="Quantity:").grid(row=0, column=0)
        self.quantity_entry = tk.Entry(self.trade_frame)
        self.quantity_entry.grid(row=0, column=1)

        tk.Button(self.trade_frame, text="Buy", command=self.buy_stock).grid(row=1, column=0, pady=5)
        tk.Button(self.trade_frame, text="Sell", command=self.sell_stock).grid(row=1, column=1, pady=5)

        # Portfolio display
        self.portfolio_label = tk.Label(root, text="Portfolio: Cash $10000.00 | Stocks: {}")
        self.portfolio_label.pack(pady=5)

        # Charts frame
        self.charts_frame = tk.Frame(root)
        self.charts_frame.pack(fill=tk.BOTH, expand=True)

        # 显示区域：Treeview表格
        self.tree = ttk.Treeview(root, columns=("项目", "值"), show="headings", height=20)
        self.tree.heading("项目", text="项目")
        self.tree.heading("值", text="值")
        self.tree.column("项目", width=200, anchor="center")
        self.tree.column("值", width=200, anchor="center")
        self.tree.pack(pady=10, fill=tk.BOTH, expand=True)

        # Intraday chart
        self.fig_intra, self.ax_intra = plt.subplots(figsize=(4, 3))
        self.canvas_intra = FigureCanvasTkAgg(self.fig_intra, master=self.charts_frame)
        self.canvas_intra.get_tk_widget().pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Historical chart
        self.fig_hist, self.ax_hist = plt.subplots(figsize=(4, 3))
        self.canvas_hist = FigureCanvasTkAgg(self.fig_hist, master=self.charts_frame)
        self.canvas_hist.get_tk_widget().pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Thread for real-time price update
        self.update_thread = None
        self.running = False

    def load_data(self):
        symbol = self.symbol_entry.get().upper()
        engine = StockMatchingEngine('AAPL')
        if not symbol:
            messagebox.showerror("Error", "Enter a stock symbol")
            return

        # Fetch and plot historical

        hist_df = get_historical_data(symbol)
        if not hist_df.empty:
            self.ax_hist.clear()
            self.ax_hist.plot(hist_df['timestamp'], hist_df['close'], label='Close Price')
            self.ax_hist.set_title(f"{symbol} 30-Day Price Trend")
            self.ax_hist.set_xlabel("Date")
            self.ax_hist.set_ylabel("Price")
            self.ax_hist.legend()
            self.canvas_hist.draw()

        # Fetch and plot intraday
        intra_df = get_intraday_data(symbol)
        if not intra_df.empty:
            self.ax_intra.clear()
            self.ax_intra.plot(intra_df['timestamp'], intra_df['close'], label='Close Price')
            self.ax_intra.set_title(f"{symbol} Intraday Price Curve")
            self.ax_intra.set_xlabel("Time")
            self.ax_intra.set_ylabel("Price")
            self.ax_intra.legend()
            self.canvas_intra.draw()

        # Start real-time price update
        self.running = True
        if self.update_thread is None or not self.update_thread.is_alive():
            self.update_thread = threading.Thread(target=self.update_price, args=(symbol,))
            self.update_thread.start()
            return

        self.update_portfolio()

    def update_price(self, symbol):
        while self.running:
            price = get_current_price(symbol)
            if price:
                self.price_label.config(text=f"Current Price: ${price:.2f}")
            time.sleep(60)  # Update every minute

    def buy_stock(self):
        symbol = self.symbol_entry.get().upper()
        try:
            quantity = float(self.quantity_entry.get())
            price = get_current_price(symbol)
            if price and portfolio['cash'] >= quantity * price:
                portfolio['cash'] -= quantity * price
                if symbol in portfolio['stocks']:
                    portfolio['stocks'][symbol] += quantity
                else:
                    portfolio['stocks'][symbol] = quantity
                messagebox.showinfo("Success", f"Bought {quantity} shares of {symbol} at ${price:.2f}")
                self.update_portfolio()
            else:
                messagebox.showerror("Error", "Insufficient cash or invalid price")
        except ValueError:
            messagebox.showerror("Error", "Invalid quantity")

    def sell_stock(self):
        symbol = self.symbol_entry.get().upper()
        try:
            quantity = float(self.quantity_entry.get())
            if symbol in portfolio['stocks'] and portfolio['stocks'][symbol] >= quantity:
                price = get_current_price(symbol)
                if price:
                    portfolio['cash'] += quantity * price
                    portfolio['stocks'][symbol] -= quantity
                    if portfolio['stocks'][symbol] == 0:
                        del portfolio['stocks'][symbol]
                    messagebox.showinfo("Success", f"Sold {quantity} shares of {symbol} at ${price:.2f}")
                    self.update_portfolio()
            else:
                messagebox.showerror("Error", "Insufficient shares")
        except ValueError:
            messagebox.showerror("Error", "Invalid quantity")

    def update_portfolio(self):
        stocks_str = ", ".join([f"{k}: {v}" for k, v in portfolio['stocks'].items()])
        self.portfolio_label.config(text=f"Portfolio: Cash ${portfolio['cash']:.2f} | Stocks: {stocks_str}")

    def on_closing(self):
        self.running = False
        self.root.destroy()

# Run the app
if __name__ == "__main__":
    root = tk.Tk()
    app = StockTradingApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()