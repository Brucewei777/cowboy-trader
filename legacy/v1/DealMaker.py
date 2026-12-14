import heapq
from collections import defaultdict, deque
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import List, Dict, Optional, Tuple
import time
import json
from decimal import Decimal
import pandas as pd
from pandas import DataFrame


@dataclass
class Order:
    order_id: str
    side: str  # 'BUY' or 'SELL'
    price: Decimal
    quantity: int
    timestamp: float
    user_id: str  # 可选，用于多用户

    def __lt__(self, other):
        # 用于heapq：BUY侧最大堆（价格降序），SELL侧最小堆（价格升序）
        if self.price != other.price:
            return self.price > other.price if self.side == 'BUY' else self.price < other.price
        return self.timestamp < other.timestamp  # 时间优先，早的先（小timestamp先）


class StockMatchingEngine:
    def __init__(self, open_price: Decimal = Decimal('7.22')):
        self.symbol = "symbol"
        self.accounts = {}
        # 价格水平聚合：Dict[price, deque[orders]] FIFO队列维护时间优先
        self.bids: Dict[Decimal, deque[Order]] = defaultdict(deque)  # BUY: 最高价优先
        self.asks: Dict[Decimal, deque[Order]] = defaultdict(deque)  # SELL: 最低价优先

        # 价格堆：BUY用负价格模拟最大堆
        self.bid_prices: List[Decimal] = []  # [-price, price] for max-heap sim
        self.ask_prices: List[Decimal] = []

        # 所有订单追踪
        self.orders: Dict[str, Order] = {}
        self.next_order_id = 0

        # 成交记录
        self.trades: List[Dict] = []

        # 五档盘口缓存（top 5）
        self._top_bids = []
        self._top_asks = []

        #当前最新价格
        self.current_price:Decimal = open_price
        self.close_price:Decimal = open_price  #上一交易日的收盘价

        self.open_price:Decimal = open_price
        #close_price = open_price
        self.high_price:Decimal = self.open_price
        self.low_price:Decimal = self.open_price
        self.vol = 0
        self.price_vol = Decimal('0.0')

        self.intraday_kline = {}
        #当日价格信息
        self.time_array = []
        self.price_dict = {}
        self.time_span = 2 #每天的交易时长（分钟）
        #self._init_intraday_time_array()
        self.time_difference = None

    def initialize_data(self):
        today = datetime.today()
        #无论合适打开软件，都要求交易是从9：30开始，因此需要计算时间差
        self.time_difference = datetime(today.year, today.month, today.day, 9, 30)- pd.Timestamp.now()
        self._init_intraday_time_array()

        self.current_price:Decimal = self.open_price
        self.close_price:Decimal = self.open_price  #上一交易日的收盘价

        self.high_price:Decimal = self.open_price
        self.low_price:Decimal = self.open_price
        self.vol = 0
        self.price_vol = Decimal('0.0')



    def _init_intraday_time_array(self):
        today = datetime.today()
        self.time_array.clear()
        self.price_dict.clear()
        for i in range(1,self.time_span):
            temp_time = datetime(today.year, today.month, today.day, 9, 30+i-1)
            self.time_array.append(temp_time)

    def set_accounts(self,_accounts:{}):
        self.accounts = _accounts

    def _get_next_id(self) -> str:
        self.next_order_id += 1
        return f"{self.next_order_id:06d}"

    def _update_price_heaps(self):
        self.bid_prices = sorted(self.bids.keys(), reverse=True)[:5]
        self.ask_prices = sorted(self.asks.keys())[:5]

    def _get_top_bids(self, depth: int = 5) -> List[Tuple[Decimal, int]]:
        prices = sorted(self.bids.keys(), reverse=True)[:depth]
        return [(p, sum(o.quantity for o in orders)) for p, orders in self.bids.items() if p in prices]

    def _get_top_asks(self, depth: int = 5) -> List[Tuple[Decimal, int]]:
        prices = sorted(self.asks.keys())[:depth]
        return [(p, sum(o.quantity for o in orders)) for p, orders in self.asks.items() if p in prices]

    def add_limit_order(self, side: str, price: Decimal, quantity: int, user_id: str) -> List[Dict]:
        """
        添加限价单，价格-时间优先撮合
        返回成交列表
        """
        if quantity <= 0 or price <= 0:
            return []

        order_id = self._get_next_id()
        timestamp = time.time()
        order = Order(order_id, side, price, quantity, timestamp, user_id)
        self.orders[order_id] = order

        trades = []
        if side == 'BUY':
            # 撮合asks（卖单，最低价先）
            while quantity > 0 and self.ask_prices and self.ask_prices[0] <= price:
                ask_price = self.ask_prices[0]
                trades.extend(self._match_price_level(order, self.asks[ask_price], ask_price, quantity))
                self.current_price = ask_price
                if not self.asks[ask_price]:
                    del self.asks[ask_price]
                    heapq.heappop(self.ask_prices)
                    self._update_price_heaps()
                quantity -= sum(t['qty'] for t in trades[-len(trades):])  # 更新剩余量

            # 剩余挂单
            if quantity > 0:
                self.bids[price].append(order)
                #heapq.heappush(self.bid_prices, price)  # 模拟最大堆

        else:  # SELL
            while quantity > 0 and self.bid_prices and self.bid_prices[0] >= price:
                bid_price = self.bid_prices[0]
                trades.extend(self._match_price_level(order, self.bids[bid_price], bid_price, quantity))
                self.current_price = bid_price
                if not self.bids[bid_price]:
                    del self.bids[bid_price]
                    heapq.heappop(self.bid_prices)
                    self._update_price_heaps()
                quantity -= sum(t['qty'] for t in trades[-len(trades):])

            if quantity > 0:
                self.asks[price].append(order)
                #heapq.heappush(self.ask_prices, price)

        self._update_price_heaps()
        self.trades.extend(trades)
        # 更新订单剩余量
        if order_id in self.orders:
            self.orders[order_id].quantity -= sum(t['qty'] for t in trades if t['aggressor_id'] == order_id)
        return trades

    def _match_price_level(self, aggressor: Order, passive_orders: deque[Order], passive_price: Decimal, max_qty: int) -> List[Dict]:
        trades = []
        while passive_orders and max_qty > 0:
            passive = passive_orders[0]
            trade_qty = min(passive.quantity, max_qty)
            trade = {
                'trade_id': f"trade_{len(self.trades)+len(trades)}",
                'price': passive_price,
                'qty': trade_qty,
                'buy_id': aggressor.order_id if aggressor.side == 'BUY' else passive.order_id,
                'sell_id': aggressor.order_id if aggressor.side == 'SELL' else passive.order_id,
                'timestamp': time.time(),
                'aggressor_id': aggressor.order_id
            }
            trades.append(trade)
            self.vol = self.vol + trade_qty
            self.price_vol = self.price_vol + trade_qty * passive_price
            passive.quantity -= trade_qty

            if passive.quantity == 0:
                passive_orders.popleft()
                if passive.order_id in self.orders:
                    del self.orders[passive.order_id]
            max_qty -= trade_qty

            if passive.user_id not in self.accounts.keys():
                print("why?")
            passive_user = self.accounts[passive.user_id]
            #aggressor_user = self.accounts[aggressor.user_id]
            if aggressor.side == 'BUY':
                passive_user.tradable_stocks = passive_user.tradable_stocks - trade_qty
                passive_user.freeze_stock = passive_user.freeze_stock - trade_qty
                passive_user.cash = passive_user.cash + trade_qty * passive_price
                # aggressor_user.untradable_stocks = aggressor_user.untradable_stocks + trade_qty
                # aggressor_user.cash = aggressor_user.cash - trade_qty * passive_price
            elif aggressor.side == 'SELL':
                passive_user.untradable_stocks = passive_user.untradable_stocks + trade_qty
                passive_user.freeze_cash = passive_user.freeze_cash - trade_qty * passive_price

                # aggressor_user.tradable_stocks = aggressor_user.tradable_stocks - trade_qty
                # aggressor_user.cash = aggressor_user.cash + trade_qty * passive_price



        return trades

    def cancel_order(self, order_id: str) -> bool:
        if order_id not in self.orders:
            return False
        order = self.orders[order_id]
        if order.side == 'BUY':
            for price_level in self.bids.values():
                for i, o in enumerate(price_level):
                    if o.order_id == order_id:
                        del price_level[i]
                        break
            if not self.bids[order.price]:
                del self.bids[order.price]
        else:
            for price_level in self.asks.values():
                for i, o in enumerate(price_level):
                    if o.order_id == order_id:
                        del price_level[i]
                        break
            if not self.asks[order.price]:
                del self.asks[order.price]
        del self.orders[order_id]
        self._update_price_heaps()
        return True

    def get_orderbook(self, depth: int = 5) -> Dict:
        top_bids = self._get_top_bids(depth)
        top_asks = self._get_top_asks(depth)
        spread = top_asks[0][0] - top_bids[0][0] if top_asks and top_bids else 0
        return {
            'symbol': self.symbol,
            'top_bids': top_bids,
            'top_asks': top_asks,
            'spread': spread,
            'best_bid': top_bids[0][0] if top_bids else 0,
            'best_ask': top_asks[0][0] if top_asks else 0,
            'total_trades': len(self.trades)
        }

    def get_recent_trades(self, limit: int = 10) -> List[Dict]:
        return self.trades[-limit:]

    def get_intra_day_price(self):
        if self.time_difference is None:
            now_minute = datetime.strptime('2026-01-11 09:30:00', "%Y-%m-%d %H:%M:%S")
        else:
            now_minute = pd.Timestamp.now()+self.time_difference
            now_minute = now_minute.floor('min')

        #{开盘': 'Open', '收盘': 'Close', '最高': 'High', '最低': 'Low', '成交量': 'Volume'}
        if now_minute in self.time_array:
            self.price_dict[now_minute] = self.current_price
        else:
            self.time_array.append(now_minute)
            self.price_dict[now_minute] = self.current_price

        #close_price = self.current_price
        if self.current_price > self.high_price:
            self.high_price = self.current_price
        elif self.current_price < self.low_price:
            self.low_price = self.current_price

        self.intraday_kline = {'Open':self.open_price,
                               'Close':self.current_price,
                               'High':self.high_price,
                               'Low':self.low_price,
                               'Volume':self.vol,
                               '成交额':self.price_vol,
                               '振幅':Decimal('0.0'),
                               '涨跌幅':(self.current_price-self.open_price)/self.open_price,
                               '涨跌额':self.current_price-self.open_price,
                               '换手率':self.vol/3.11/10000/10000,
                               '当前':self.current_price}

        d = {'day': self.time_array, 'close': list(self.price_dict.values())}
        return DataFrame(d)

    def get_snapshot(self) -> DataFrame:
        bid_snap = {}
        item_array = []
        value_array = []
        i = 1
        for item in self.bid_prices:
            vol = 0
            for i_order in self.bids[item]:
                vol = vol + i_order.quantity
            item_array.append(f"buy_{i}")
            value_array.append(item)
            item_array.append(f"buy_{i}_vol")
            value_array.append(int(vol/100))
            i = i + 1

        i = 1

        for item in self.ask_prices:
            vol = 0
            for i_order in self.asks[item]:
                vol = vol + i_order.quantity
            item_array.append(f"sell_{i}")
            value_array.append(item)
            item_array.append(f"sell_{i}_vol")
            value_array.append(int(vol/100))
            i = i + 1

        d = {'item':item_array,'value':value_array}
        return DataFrame(d)

    def settlement(self):
        #结算bid
        for key in self.bids:
            for _order in self.bids[key]:
                _account  = self.accounts[_order.user_id]
                _account.cash = _account.cash + _order.price * _order.quantity
                _account.freeze_cash = _account.freeze_cash -  _order.price * _order.quantity

        self.bids.clear()

        #结算ask
        for key in self.asks:
            for _order in self.asks[key]:
                _account  = self.accounts[_order.user_id]
                _account.tradable_stocks = _account.tradable_stocks +  _order.quantity
                _account.freeze_stock = _account.freeze_stock -  _order.quantity

        self.asks.clear()
        self.intraday_kline.clear()
        self.close_price = self.current_price

# 示例使用 & 测试
if __name__ == "__main__":
    engine = StockMatchingEngine('AAPL')

    # 添加一些订单
    print("=== 添加初始订单 ===")
    #engine.add_limit_order('BUY', Decimal('100.0'), 10, 'user1')


    df = engine.get_snapshot()

    #print(json.dumps(engine.get_orderbook(), indent=2))

    # 主动买入撮合
    print("\n=== 买入撮合 ===")
    #trades = engine.add_limit_order('BUY', Decimal('100.8'), 30, 'aggressor1')

    print("\n=== 当前盘口 ===")
    #print(json.dumps(engine.get_orderbook(), indent=2))

    print("\n=== 最近成交 ===")
    #print(json.dumps(engine.get_recent_trades(5), indent=2))

    print("\n=== 取消订单测试 ===")
    engine.cancel_order('000001')  # 示例ID，根据实际调整
    #print(json.dumps(engine.get_orderbook(), indent=2))