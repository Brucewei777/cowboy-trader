# -*- coding: utf-8 -*-
"""市场（V2 重写）：账户池、按天建市、AI 驱动、收盘结算、存档。

与旧版相比：
- 账户生成修正（5 万个 AI 账户全部持股、总股本精确、现金档位按 config）；
- 每 tick 采样 `accounts_per_tick` 个 AI 账户产生订单流；
- 收盘顺序修正：先撤掉全部委托（释放冻结），再做账户日结（T+1 解禁）；
- 提供 `summary()` 供守恒/行情测试与调参脚本使用；
- `save()` / `load()` 支持存档续玩（UI 下一阶段接入）。
"""
from __future__ import annotations

import pickle
import random
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from scipy.stats import pareto

from config import MarketConfig, D
from DealMaker import StockMatchingEngine
from TradingAccount import TradingAccount
from TradingModel import TradingModel
from Tools import UtilTools


class ShareMarket:
    """一个单标的模拟市场。"""

    def __init__(self, config: Optional[MarketConfig] = None):
        self.config = config or MarketConfig()
        self.engine: Optional[StockMatchingEngine] = None
        self.accounts: Dict[str, TradingAccount] = {}
        self.master_account: Optional[TradingAccount] = None
        self.ai_accounts_keys: List[str] = []
        self.date_array: List[str] = []
        self.date_index: int = -1     # -1 表示新游戏
        self.trading_model = TradingModel(self.config)
        self.rng = random.Random(self.config.seed + 1)
        self.np_rng = np.random.default_rng(self.config.seed)
        self.last_close: Decimal = self.config.open_price
        self.daily_summary: List[dict] = []

    # ------------------------------------------------------------------ 数据文件
    def _data_path(self, name: str) -> Optional[Path]:
        for base in (Path.cwd(), Path(__file__).resolve().parent):
            path = base / name
            if path.exists():
                return path
        return None

    def load_trans_data(self) -> Optional[pd.DataFrame]:
        """新游戏返回历史 K 线；续玩（date_index >= 0）返回 None。"""
        if self.date_index < 0:
            path = self._data_path(self.config.history_file)
            if path is not None:
                return pd.read_pickle(path)
        return None

    # ------------------------------------------------------------------ 建市
    def build_market(self, open_price=None) -> None:
        """（重新）建立当日撮合引擎；首次调用会初始化账户池。"""
        price = D(open_price) if open_price is not None else self.config.open_price
        self.engine = StockMatchingEngine(self.config, open_price=price)
        self._load_data()

    def _load_data(self) -> None:
        if self.date_index < 0:
            self._initialize_data()
        elif not self.accounts:
            self._load_saved_data()
        self.engine.set_accounts(self.accounts)

    def _initialize_data(self) -> None:
        cfg = self.config
        random.seed(cfg.seed)
        self.accounts = {}
        self.master_account = TradingAccount(cfg.master_cash, cfg.master_stocks, risk_preference=3)
        self.master_account.record_history = True
        self.date_array = UtilTools.generate_trading_dates(cfg.days, cfg.start_date)
        self.generate_account(cfg.ai_accounts)
        self.ai_accounts_keys = list(self.accounts.keys())
        self.accounts[str(self.master_account.user_id)] = self.master_account
        self.last_close = cfg.open_price

    def generate_account(self, amount: int) -> None:
        """生成 AI 账户：Pareto 持股（每人至少 1 手）、分档现金、风险偏好。"""
        cfg = self.config
        n = int(amount)
        if n <= 0:
            return
        samples = pareto.rvs(cfg.pareto_alpha, size=n, random_state=int(self.np_rng.integers(0, 2**31 - 1)))
        lots_total = cfg.ai_shares_total // cfg.lot_size
        scaled = samples / samples.sum() * lots_total
        lots = np.maximum(1, np.round(scaled).astype(np.int64))

        diff = lots_total - int(lots.sum())
        if diff != 0:
            steps = min(abs(diff), n * 10)
            for _ in range(steps):
                idx = int(self.np_rng.integers(0, n))
                if diff > 0:
                    lots[idx] += 1
                    diff -= 1
                elif lots[idx] > 1:
                    lots[idx] -= 1
                    diff += 1
                if diff == 0:
                    break
        if diff != 0:
            # 极端兜底：把差额加到最大持仓上
            lots[int(np.argmax(lots))] += diff

        levels = cfg.cash_levels
        cash_probs = np.array(cfg.cash_probs, dtype=float)
        cash_probs = cash_probs / cash_probs.sum()   # 容错：配置里的概率允许有微小舍入误差
        cash_arr = self.np_rng.choice(np.array(levels, dtype=np.int64), size=n, p=cash_probs)
        jitter = self.np_rng.normal(0.0, cfg.cash_jitter, size=n)
        price = self.engine.open_price if self.engine is not None else cfg.open_price
        user_ids = [uuid.uuid4() for _ in range(n)]
        for i in range(n):
            cash = D(int(cash_arr[i]) * cfg.cash_unit) * (Decimal("1") + D(round(float(jitter[i]), 4)))
            if cash < Decimal("1000"):
                cash = Decimal("1000")
            acct = TradingAccount(cash, int(lots[i]) * cfg.lot_size)
            acct.user_id = user_ids[i]
            acct.cal_risk_prefer(price)
            self.accounts[str(acct.user_id)] = acct

    # ------------------------------------------------------------------ 行情推进
    def run_market(self) -> None:
        """推进一个 tick：AI 订单流进入撮合引擎。"""
        if self.engine is None:
            return
        self.engine.tick()
        keys = self.ai_accounts_keys
        if not keys:
            return
        sample_size = min(self.config.accounts_per_tick, len(keys))
        for key in self.rng.sample(keys, sample_size):
            account = self.accounts.get(key)
            if account is None:
                continue
            spec = self.trading_model.decide(account, self.engine)
            if spec:
                self.engine.submit_order(spec["side"], spec["price"], spec["quantity"], key)

    def close_market(self) -> None:
        """收盘：先撤单释放冻结，再账户日结（T+1 解禁）。"""
        if self.engine is None:
            return
        self.engine.settlement()
        for account in self.accounts.values():
            account.settle_day()
        self.last_close = self.engine.current_price
        self.engine.close_price = self.last_close
        self.daily_summary.append({
            "date": self.date_array[self.date_index] if 0 <= self.date_index < len(self.date_array) else "",
            "close": str(self.last_close),
            "volume": self.engine.vol,
            "amount": str(self.engine.price_vol),
            "trades": len(self.engine.trades),
            "high": str(self.engine.high_price),
            "low": str(self.engine.low_price),
        })

    # ------------------------------------------------------------------ 健康检查
    def summary(self) -> dict:
        money = Decimal("0")
        stocks = 0
        negatives = {"cash": 0, "freeze_cash": 0, "tradable_stocks": 0,
                     "untradable_stocks": 0, "freeze_stock": 0}
        for account in self.accounts.values():
            money += account.cash + account.freeze_cash
            stocks += account.total_stocks
            for field in negatives:
                if getattr(account, field) < 0:
                    negatives[field] += 1
        return {
            "accounts": len(self.accounts),
            "money": money,
            "stocks": stocks,
            "negatives": negatives,
            "current_price": self.engine.current_price if self.engine else None,
            "open_price": self.engine.open_price if self.engine else None,
            "high": self.engine.high_price if self.engine else None,
            "low": self.engine.low_price if self.engine else None,
            "vol": self.engine.vol if self.engine else 0,
            "trades": len(self.engine.trades) if self.engine else 0,
            "book_bid": sum(len(v) for v in self.engine.bids.values()) if self.engine else 0,
            "book_ask": sum(len(v) for v in self.engine.asks.values()) if self.engine else 0,
        }

    # ------------------------------------------------------------------ 存档
    def save(self, path: Optional[str] = None) -> str:
        cfg = self.config
        target = Path(path) if path else Path(cfg.save_file)
        with open(target, "wb") as f:
            pickle.dump({
                "version": 2,
                "date_index": self.date_index,
                "date_array": self.date_array,
                "accounts": self.accounts,
                "master_id": str(self.master_account.user_id) if self.master_account else None,
                "last_close": self.last_close,
                "daily_summary": self.daily_summary,
                "config": cfg,
            }, f, protocol=pickle.HIGHEST_PROTOCOL)
        return str(target)

    def _load_saved_data(self) -> None:
        path = self._data_path(self.config.save_file)
        if path is None:
            return
        with open(path, "rb") as f:
            data = pickle.load(f)
        self.date_index = data.get("date_index", self.date_index)
        self.date_array = data.get("date_array", [])
        self.accounts = data.get("accounts", {})
        master_id = data.get("master_id")
        self.master_account = self.accounts.get(str(master_id)) if master_id else None
        self.last_close = data.get("last_close", self.config.open_price)
        self.daily_summary = data.get("daily_summary", [])
        self.ai_accounts_keys = [key for key in self.accounts.keys()
                                 if not self.master_account or key != str(self.master_account.user_id)]

    def destroy_market(self) -> str:
        """旧接口兼容：退出时保存。"""
        return self.save()
