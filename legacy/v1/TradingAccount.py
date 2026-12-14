import uuid
from typing import Dict
import datetime
import random
import math

from decimal import Decimal, ROUND_HALF_UP

from DealMaker import StockMatchingEngine


class TradingAccount:
    """
    模拟交易账户类
    """

    def __init__(self, initial_cash: Decimal = 100000.00,initial_stocks: int = 100):
        """
        初始化账户

        :param initial_cash: 初始资金（人民币或美元等）
        """
        self.user_id = uuid.uuid4()
        self.cash = initial_cash                  # 可用资金
        self.freeze_cash = Decimal('0.0')
        self.freeze_stock = 0  #指申请卖出，但尚未成交的股票，属于可交易股票中的一部分，撤销后清零
        self.stocks = initial_stocks            #股票总数量 持仓: {symbol: quantity}
        self.tradable_stocks = initial_stocks   #可交易股票数量
        self.untradable_stocks = 0 #不可交易股票数量
        self.stock_price = Decimal('7.22')
        self.initial_capital :Decimal = self.cash + self.stock_price * self.stocks

        self.risk_preference = 1


        # 交易记录（可选扩展）
        self.history = []  # 列表存储每笔交易记录

    def settle_accounts(self):
        self.tradable_stocks = self.tradable_stocks + self.untradable_stocks + self.freeze_stock
        self.untradable_stocks = 0
        self.freeze_stock = 0

    def cal_risk_prefer(self,current_price:Decimal):
        items = [1,2,3,4,5] #数字越大代表越激进
        weights = [0.01, 0.05, 0.12, 0.35, 0.47]  # 对应概率，总和为1
        total_value = self.get_portfolio_value(current_price)
        if total_value > 1000000:
            self.risk_preference = random.choices(items, [0.8,0.2,0,0,0], k=1)[0]
        elif total_value > 500000:
            self.risk_preference = random.choices(items, [0.6,0.3,0.1,0,0], k=1)[0]
        else:
            self.risk_preference = random.choices(items, weights, k=1)[0]


    def buy(self, symbol: str, quantity: int, price: Decimal, trading_engine: StockMatchingEngine) -> bool:
        """
        买入股票

        :param trading_engine:
        :param symbol: 股票代码（如 "AAPL" 或 "600519.SH"）
        :param quantity: 买入数量（支持小数股，如基金）
        :param price: 当前买入价格
        :return: 是否成功
        """
        quantity = quantity * 100
        cost = quantity * price

        if cost > self.cash:
            print(f"买入失败：现金不足！需要 {cost:.2f}，可用 {self.cash:.2f}")
            return False

        tmp_trades = trading_engine.add_limit_order("BUY",price,quantity, str(self.user_id))
        used_cash = Decimal('0.0')
        comp_stock  = 0
        for item in tmp_trades:
            # 加仓
            comp_stock = comp_stock + item['qty']
            used_cash = used_cash + item['qty'] * item['price']
        # 扣款
        self.untradable_stocks = self.untradable_stocks + comp_stock
        frz_cash = (quantity - comp_stock) * price
        self.cash = self.cash - frz_cash - used_cash
        self.freeze_cash = self.freeze_cash + frz_cash



        # 记录交易
        trade = {
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": "BUY",
            "symbol": symbol,
            "quantity": quantity,
            "price": price,
            "amount": cost
        }
        self.history.append(trade)

        #print(f"买入成功：{quantity} 股 {symbol} @ {price:.2f}，花费 {cost:.2f}")
        return True

    def sell(self, symbol: str, quantity: int, price: Decimal, trading_engine: StockMatchingEngine) -> bool:
        """
        卖出股票

        :param trading_engine:
        :param symbol: 股票代码
        :param quantity: 卖出数量
        :param price: 当前卖出价格
        :return: 是否成功
        """
        quantity = quantity * 100
        if self.tradable_stocks < quantity:
            print(f"卖出失败：持仓不足！当前持有 {self.stocks:.4f} 股")
            return False

        tmp_trades = trading_engine.add_limit_order("SELL",price,quantity,str(self.user_id))
        comp_stock  = 0
        tmp_revenue = Decimal('0.0')
        for item in tmp_trades:
            # 加仓
            comp_stock = comp_stock + item['qty']
            tmp_revenue = tmp_revenue + item['qty'] * item['price']
        # 扣款
        self.freeze_stock = self.freeze_stock + quantity - comp_stock
        self.tradable_stocks = self.tradable_stocks - quantity

        self.cash = self.cash + tmp_revenue


        # 记录交易
        trade = {
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": "SELL",
            "symbol": symbol,
            "quantity": quantity,
            "price": price,
            "amount": tmp_revenue
        }
        self.history.append(trade)

        print(f"卖出成功：{quantity} 股 {symbol} @ {price:.2f}，收入 {tmp_revenue:.2f}-----{datetime.datetime.now()}")
        return True

    def get_portfolio_value(self, current_price: Decimal) -> Decimal:
        """
        计算当前总资产（需提供最新价格字典）
        :param current_price
        :return: 总资产价值
        """
        stock_value = current_price * (self.tradable_stocks + self.untradable_stocks)
        return stock_value + self.cash + self.freeze_cash

    # def show_account(self, current_prices: Dict[str, float] = None):
    #     """打印账户概览"""
    #     print("\n=== 账户信息 ===")
    #     print(f"风险偏好：{self.get_risk_level()}")
    #     print(f"可用资金：{self.cash:.2f}")
    #     print(f"持仓股票：{self.stocks} 只")
    #     for  qty in self.stocks.items():
    #         price = current_prices.get(sym, 0) if current_prices else "N/A"
    #         value = qty * price if isinstance(price, (int, float)) else "N/A"
    #         print(f"  {sym}: {qty:.4f} 股  ->  当前市值: {value}")
    #
    #     if current_prices:
    #         total = self.get_portfolio_value(current_prices)
    #         print(f"总资产价值：{total:.2f}")
    #     print("=================\n")

    def trade_shares(self, symbol, _operation,trading_engine: StockMatchingEngine):
        current_price = trading_engine.current_price

        change_limit = ( trading_engine.close_price / 10 ).quantize(Decimal('0.00'), rounding=ROUND_HALF_UP)
        deal_price = trading_engine.current_price

        if _operation == 'BUY':
            if (trading_engine.current_price-trading_engine.close_price/trading_engine.close_price) < -0.07:
                deal_price = trading_engine.close_price - change_limit
            else:
                increase = ['0','0.01','0.02','0.03','0.04','0.05'] #基于当前价格的上浮额度
                weights = [0.25, 0.22, 0.19, 0.15,0.12, 0.07]  # 对应概率，总和为1
                deal_price = trading_engine.current_price - Decimal(random.choices(increase, weights=weights, k=1)[0])

            invest = math.floor(self.cash * self.risk_preference/500/deal_price) #为什么除以5*100，100是指1手100股
            self.buy(symbol,invest,deal_price,trading_engine)

        elif _operation == 'SELL':
            temp_result = (trading_engine.current_price-trading_engine.close_price)/trading_engine.close_price
            print(temp_result)
            if temp_result > 0.08:#如果上涨幅度超过8%，就按10%卖出
                deal_price = trading_engine.close_price + change_limit
            else:
                increase = ['0','0.01','0.02','0.03','0.04','0.05']
                weights = [0.25, 0.22, 0.19, 0.15,0.12, 0.07]  # 对应概率，总和为1
                deal_price = trading_engine.current_price + Decimal(random.choices(increase, weights=weights, k=1)[0])
            invest = int(self.tradable_stocks * self.risk_preference/500)
            self.sell(symbol,invest,deal_price,trading_engine)



# ==================== 使用示例 ====================
if __name__ == "__main__":
    # 创建一个稳健型账户，初始资金10万元
    account = TradingAccount(Decimal('100000'),0)

    #account.show_account()

