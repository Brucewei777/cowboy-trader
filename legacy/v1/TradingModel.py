from DealMaker import StockMatchingEngine
from TradingAccount import TradingAccount
import random

class TradingModel:
    def __init__(self, initial_position=0):
        self.risk_level = 1  # 1-5
        self.position = initial_position
        self.market_matrix = ['']
        self.confidence = 0.5
        self.intent_matrix={"1500":[0.12,0.8,0.08],
                            "750":[0.18,0.7,0.12],
                            "300":[0.22,0.6,0.18],
                            "75":[0.3,0.5,0.2]}

    def calculate_confidence(self, market_data: int, s_account: TradingAccount,trading_engine: StockMatchingEngine): #market_data代表大盘趋势
        buy_opt = ["BUY","HOLD","SELL"]
        sell_opt = ["SELL","HOLD","BUY"]
        operation = "HOLD"
        property_level = "1500"
        account_total_value = s_account.get_portfolio_value(trading_engine.current_price)
        if account_total_value >= 1000*10000:
            property_level = "1500"
        elif account_total_value >= 500*10000:
            property_level = "750"
        elif account_total_value >= 100*10000:
            property_level = "300"
        else:
            property_level = "75"

        if market_data >= 0:
            operation = random.choices(buy_opt, self.intent_matrix[property_level], k=1)[0]
        else:
            operation = random.choices(sell_opt, self.intent_matrix[property_level], k=1)[0]


        symbol = "600778"
        s_account.trade_shares(symbol,operation,trading_engine)


    # def calculate_signal(self, market_data, stock_data):
    #     # 1. 特征工程
    #     features = self.extract_features(market_data, stock_data)
    #
    #     # 2. 多因子评分
    #     score = self.multi_factor_scoring(features)
    #
    #     # 3. 概率估计
    #     prob_up, prob_down = self.bayesian_probability(features)
    #
    #     # 4. 风险调整
    #     risk_adjusted_score = score * self.risk_adjustment()
    #
    #     return risk_adjusted_score, prob_up, prob_down
    #
    # def decide_trade(self, signal_score, current_price):
    #     # 决策逻辑
    #     if signal_score > self.buy_threshold:
    #         action = "BUY"
    #         size = self.calculate_position_size(signal_score, current_price)
    #     elif signal_score < self.sell_threshold:
    #         action = "SELL"
    #         size = self.calculate_exit_size(signal_score, current_price)
    #     else:
    #         action = "HOLD"
    #         size = 0
    #
    #     return action, size


