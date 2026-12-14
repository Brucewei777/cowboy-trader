import pickle
import pandas as pd
import uuid
from collections import deque
from datetime import datetime, timedelta
from decimal import Decimal
import random
import numpy as np
from PySide6.QtCore import QTimer
from scipy.stats import pareto

from DealMaker import StockMatchingEngine
from TradingAccount import TradingAccount
from TradingModel import TradingModel
from Tools import UtilTools
from pathlib import Path


class ShareMarket:
    """
    模拟交易账户类
    """

    def __init__(self):
        """
        初始化账户

        :param initial_cash: 初始资金（人民币或美元等）
        :param risk_preference: 风险偏好，可选: "conservative"(保守), "moderate"(稳健), "aggressive"(激进)
        """

        self.engine :StockMatchingEngine = None
        self.percent = [0.0013,0.0021,0.0237,0.0316,0.1684,0.7734]#账号所拥有现金的几个阶梯的概率
        self.volume = [1500,750,300,75,30,5]#账号所拥有现金的几个阶梯，1500指15,000,000，所以后面要乘以10000
        self.change_dic = {1500:500,750:250,300:200,75:25,30:20,5:4}

        self.trading_model = TradingModel()

        # 参数设置
        self.num_investors = 25000  # 投资者数量
        self.total_shares = 2000000  # 总股票 2亿股，因为要按幂律分布，先2000000，程序中会乘以100
        self.alpha = 2.5  # 幂律指数（alpha > 1，长尾分布；2.0~3.0 常见于财富分布）
        self.xm = 1  # 最小持股量（Pareto 参数）
        #计时器
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.run_market)  # 每到时间就调用 refresh_data
        self.accounts = {} #在这个市场创建50000个账号

        self.master_account = None
        self.ai_accounts_keys = []

        self.date_array = None
        self.date_index = -1 #-1代表程序是首次开始运行，一切都是崭新的开始
        self.config_dic = {}


    def _initialize_data(self):
        #程序首次运行
        initial_cash = Decimal('50000000')#玩家的初始资金
        self.master_account = TradingAccount(initial_cash,0)
        self.master_account.tradable_stocks = 100000000
        self.date_array = UtilTools.generate_dates(30,'2026-01-10')#游戏的时长为30个交易日
        self.generate_account(50000)


    def _load_saved_data(self):
        # 获取今天日期（当前日期是 2026-01-03）
        if Path("config.pkl").exists():
            with open('config.pkl', 'rb') as f:
                if f:
                    self.config_dic = pickle.load(f)
                    self.date_index = self.config_dic['date_index']
                    # self.master_account.cash = self.config_dic['cash']
                    # self.master_account.freeze_cash = self.config_dic['frz_cash']
                    # self.master_account.tradable_stocks = self.config_dic['tr_stocks']
                    # self.master_account.untradable_stocks = self.config_dic['untra_stocks']
                    # self.master_account.freeze_stock = self.config_dic['frz_stocks']
                    master_id = self.config_dic['master_id']
        else:
            print("config.pkl文件不存在。")

        if Path("accounts.pkl").exists():
            self.accounts = pd.read_pickle('accounts.pkl')
            self.master_account = self.accounts[master_id]

    def load_trans_data(self):
        #加载交易数据
        if self.date_index < 0:
            return pd.read_pickle("original_data.pkl")
        else:
            return None

    def _load_data(self):
        if self.date_index < 0 :
            self._initialize_data()
        else:
            if not self.accounts:
                self._load_saved_data()

        self.engine.set_accounts(self.accounts)


    def build_market(self, _open_price:Decimal):
        self.engine = StockMatchingEngine( open_price = _open_price )
        self._load_data()



    #close market是用于每天的交易结束后需要处理的内容，包括参数刷新，账户资产结算等内容
    def close_market(self):
        #self.refresh_timer.stop()
        for s_account in self.accounts.values():
            s_account.settle_accounts()

        self.engine.settlement()

    # def open_market(self,_engine:StockMatchingEngine):
    #     if self.day_index >= 60:
    #         return -1      #超过60天就结束
    #     else:
    #         self.refresh_timer.start(1000)# 单位：毫秒，30000 = 30秒
    #         self.start_time = datetime.now()
    #         self.run_market(_engine)
    #         self.day_index = self.day_index + 1
    #         return 1

    def generate_account(self,amount: int):
        # 生成 Pareto 分布样本（幂律）
        # Pareto: P(x) ∝ (x / xm)^(-alpha - 1) for x >= xm
        samples = pareto.rvs(self.alpha, size=self.num_investors, scale=self.xm)

        # 缩放使总和等于 total_shares
        scaled_shares = samples / samples.sum() * self.total_shares

        # 取整为整数股数（四舍五入，确保总和接近）
        integer_shares = np.round(scaled_shares).astype(int)

        # 调整总和（如果有微小偏差，随机加/减到一些投资者）
        diff = self.total_shares - integer_shares.sum()
        if diff > 0:
            # 加到随机投资者
            idx = np.random.choice(self.num_investors, int(diff), replace=True)
            integer_shares[idx] += 1
        elif diff < 0:
            # 减掉（确保不负）
            idx = np.random.choice(np.where(integer_shares > 0)[0], int(-diff), replace=True)
            integer_shares[idx] -= 1

        for i in range(1,amount):
            _level = random.choices(self.volume, self.percent, k=1)[0]
            base_cash = Decimal(str(_level)) * 15
            real_cash = base_cash + Decimal(f"{(np.random.normal(0,0.33) * self.change_dic[_level]):.2f}")
            if i < self.num_investors:
                ua = TradingAccount(real_cash * 10000, integer_shares[i] * 100)
            else:
                ua = TradingAccount(real_cash * 10000, 0)
            ua.cal_risk_prefer(self.engine.current_price)
            self.accounts[str(ua.user_id)] = ua

        self.ai_accounts_keys = list(self.accounts.keys())
        self.accounts[str(self.master_account.user_id)] = self.master_account



    def run_market(self):
        selected = random.sample(list(self.ai_accounts_keys), k=3)
        for account_key in selected:
            self.trading_model.calculate_confidence(1, self.accounts[account_key], self.engine)

    #当程序退出时，需要将参数持久化
    def destroy_market(self):
        self.config_dic['date_index'] = self.date_index
        # self.config_dic['cash'] = self.master_account.cash
        # self.config_dic['frz_cash'] = self.master_account.freeze_cash
        # self.config_dic['tra_stocks'] = self.master_account.tradable_stocks
        # self.config_dic['untra_stocks'] = self.master_account.untradable_stocks
        # self.config_dic['frz_stocks'] = self.master_account.freeze_stock
        self.config_dic['master_id'] = self.master_account.user_id


        # if self.master_account.user_id in self.accounts:
        #     del self.accounts[self.master_account.user_id]
        with open('accounts.pkl', 'wb') as f:  # 注意二进制模式 'wb'
            pickle.dump(self.accounts, f, protocol=pickle.HIGHEST_PROTOCOL)
        print("账户信息保存成功！")
        with open('config.pkl', 'wb') as f:
            pickle.dump(self.config_dic, f, protocol=pickle.HIGHEST_PROTOCOL)
        print("Market配置信息保存成功！")
# ==================== 使用示例 ====================
if __name__ == "__main__":
    # 创建一个稳健型账户，初始资金10万元
    market = ShareMarket()
