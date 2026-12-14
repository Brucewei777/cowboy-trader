# -*- coding: utf-8 -*-
"""市场（V3）：账户池 + 画像分化 + 大盘指数 + 情绪/消息 + 订单生命周期 + 存档。

每 tick 的顺序：
1. 撮合引擎推进模拟时钟；
2. 大盘指数按配置幅度随机变化（默认 ±0.02%）；
3. 更新市场情绪、按概率触发突发消息；
4. 构建市场环境快照（大盘涨跌、个股涨跌、情绪、日内活跃度）；
5. 采样 `accounts_per_tick` 个 AI 账户：先做委托管理（撤单/追价），再按画像决策下新单。
"""
from __future__ import annotations

import pickle
import random
import uuid
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from config import MarketConfig, D
from DealMaker import StockMatchingEngine, q2
from MarketIndex import MarketIndex
from TradingAccount import TradingAccount
from TradingModel import MarketContext, TradingModel, clip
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
        self.date_index: int = -1
        self.trading_model = TradingModel(self.config)
        self.index = MarketIndex(self.config, random.Random(self.config.seed + 7))
        self.rng = random.Random(self.config.seed + 1)
        self.np_rng = np.random.default_rng(self.config.seed)
        self.last_close: Decimal = self.config.open_price
        self.daily_summary: List[dict] = []

        # 情绪 / 消息
        self.sentiment: float = 0.0
        self.news: Optional[dict] = None
        self.news_log: List[dict] = []

        # 行为统计（给 run_sim / analyze_ai 用）
        self.behavior_stats: Counter = Counter()
        self.persona_actions: Counter = Counter()

    # ------------------------------------------------------------------ 数据文件
    def _data_path(self, name: str) -> Optional[Path]:
        for base in (Path.cwd(), Path(__file__).resolve().parent):
            path = base / name
            if path.exists():
                return path
        return None

    def load_trans_data(self) -> Optional[pd.DataFrame]:
        if self.date_index < 0:
            path = self._data_path(self.config.history_file)
            if path is not None:
                return pd.read_pickle(path)
        return None

    # ------------------------------------------------------------------ 建市
    def build_market(self, open_price=None, prev_close=None) -> None:
        price = D(open_price) if open_price is not None else self.config.open_price
        if prev_close is not None:
            reference_close = D(prev_close)
        elif open_price is not None:
            reference_close = price          # 本模拟里次日开盘 = 前一日收盘
        else:
            reference_close = D(self.last_close) if self.last_close is not None else price
        self.engine = StockMatchingEngine(self.config, open_price=price,
                                          prev_close=reference_close)
        self.index.start_day()
        self._load_data()
        self._seed_order_book(price)

    def _seed_order_book(self, open_price) -> None:
        """开盘前挂一批隔夜限价单，给订单簿初始深度（模拟隔夜委托）。"""
        if self.engine is None or not self.ai_accounts_keys:
            return
        cfg = self.config
        lot = cfg.lot_size
        base = float(open_price)
        tick = float(cfg.price_tick)
        per_account_lots = max(1, cfg.seed_lots_per_level // max(1, cfg.seed_accounts_per_level))
        needed = cfg.seed_levels * 2 * cfg.seed_accounts_per_level
        candidates = self.rng.sample(self.ai_accounts_keys,
                                     min(needed * 2, len(self.ai_accounts_keys)))
        idx = 0
        for level in range(cfg.seed_levels):
            offset = tick * (level + 1)
            for side, raw_price in (("BUY", base - offset), ("SELL", base + offset)):
                price = q2(raw_price)
                if price <= 0:
                    continue
                for _ in range(cfg.seed_accounts_per_level):
                    key = candidates[idx % len(candidates)]
                    idx += 1
                    quantity = per_account_lots * lot
                    self.engine.submit_order(side, price, quantity, key)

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
        self.master_account.set_initial_cost(cfg.open_price)
        self.date_array = UtilTools.generate_trading_dates(cfg.days, cfg.start_date)
        self.generate_account(cfg.ai_accounts)
        self.ai_accounts_keys = list(self.accounts.keys())
        self.accounts[str(self.master_account.user_id)] = self.master_account
        self.last_close = cfg.open_price
        self.sentiment = 0.0
        self.news = None
        self.news_log = []
        self.behavior_stats = Counter()
        self.persona_actions = Counter()

    # ------------------------------------------------------------------ 账户生成
    def generate_account(self, amount: int) -> None:
        """生成 AI 账户：对数正态持股/现金 + 按财富分配画像。"""
        cfg = self.config
        n = int(amount)
        if n <= 0:
            return
        lot = cfg.lot_size
        lots_total = cfg.ai_shares_total // lot

        weights = self.np_rng.lognormal(mean=cfg.holdings_lognormal_mu,
                                        sigma=cfg.holdings_lognormal_sigma, size=n)

        def lots_sum(scale: float) -> int:
            return int(np.maximum(1, np.round(weights * scale)).sum())

        lo, hi = 0.0, float(lots_total)
        for _ in range(64):
            mid = (lo + hi) / 2.0
            if lots_sum(mid) <= lots_total:
                lo = mid
            else:
                hi = mid
        lots = np.maximum(1, np.round(weights * lo).astype(np.int64))

        diff = lots_total - int(lots.sum())
        if diff > 0:
            idx = self.np_rng.integers(0, n, size=diff)
            np.add.at(lots, idx, 1)
        elif diff < 0:
            adjust = np.where(lots > 1)[0]
            for _ in range(-diff):
                i = int(adjust[self.np_rng.integers(0, len(adjust))])
                lots[i] -= 1
                if lots[i] <= 1:
                    adjust = np.where(lots > 1)[0]
                    if len(adjust) == 0:
                        break

        cash = self.np_rng.lognormal(mean=cfg.cash_lognormal_mu,
                                     sigma=cfg.cash_lognormal_sigma, size=n)
        price = self.engine.open_price if self.engine is not None else cfg.open_price

        created = []
        for i in range(n):
            raw_cash = max(cfg.cash_min, int(round(float(cash[i]))))
            acct = TradingAccount(Decimal(raw_cash), int(lots[i]) * lot)
            acct.set_initial_cost(price)      # 初始持仓补成本价（浮盈浮亏从 0 开始）
            self.accounts[str(acct.user_id)] = acct
            created.append(acct)

        # 先定风险偏好（1~5），再按风险类型分配交易逻辑；财富头部为机构
        for acct in created:
            acct.cal_risk_prefer(price)
        values = np.array([float(a.get_portfolio_value(price)) for a in created])
        order = np.argsort(-values)
        n_inst = max(1, int(round(n * cfg.institution_fraction)))
        for rank, idx in enumerate(order):
            acct = created[idx]
            if rank < n_inst:
                acct.persona = "institution"
            else:
                mix = cfg.risk_persona_mix.get(acct.risk_preference,
                                               cfg.risk_persona_mix[3])
                names = [p for p, _w in mix]
                probs = [w for _p, w in mix]
                acct.persona = self.rng.choices(names, probs, k=1)[0]

    # ------------------------------------------------------------------ 行情推进
    def run_market(self) -> None:
        if self.engine is None:
            return
        self.engine.tick()
        tick_return = self.index.tick(self.engine.sim_time)
        self._update_sentiment(tick_return)
        ctx = self._build_context()

        keys = self.ai_accounts_keys
        if not keys:
            return
        cfg = self.config
        sample_size = min(cfg.accounts_per_tick, len(keys))
        for key in self.rng.sample(keys, sample_size):
            account = self.accounts.get(key)
            if account is None:
                continue
            persona = cfg.personas.get(account.persona, cfg.personas["noise"])

            # 1) 订单生命周期：撤单 / 追价
            #    价格移动后，远离现价的「过期委托」优先撤掉/重挂，让订单簿跟随最新价位
            orders = self.engine.open_orders_for(key) if self.engine.user_orders.get(key) else []
            if orders:
                current = float(self.engine.current_price)
                has_stale = any(abs(float(order.price) - current) / current > cfg.stale_order_pct
                                for order in orders)
                manage_prob = persona.cancel_p * ctx.activity
                if has_stale:
                    manage_prob = min(1.0, manage_prob + cfg.stale_manage_prob)
                if self.rng.random() < manage_prob:
                    self._manage_orders(key, account, persona, ctx)

            # 2) 新委托：挂单数达到上限就不再下单
            open_count = len(self.engine.user_orders.get(key, ()))
            if open_count >= persona.max_orders:
                continue
            self.behavior_stats["decide_calls"] += 1
            spec = self.trading_model.decide(account, self.engine, ctx)
            if not spec:
                continue
            order, trades = self.engine.submit_order(spec["side"], spec["price"],
                                                     spec["quantity"], key)
            if order is None:
                continue
            self.behavior_stats["orders"] += 1
            self.behavior_stats["buy" if spec["side"] == "BUY" else "sell"] += 1
            if spec.get("aggressive"):
                self.behavior_stats["aggressive"] += 1
            if spec.get("limit_action") == "chase_high":
                self.behavior_stats["limit_chase_orders"] += 1
            elif spec.get("limit_action") == "dip_buy":
                self.behavior_stats["limit_dip_orders"] += 1
            # 涨跌停状态下的实际委托统计（用于验证涨停缩量/跌停抄底）
            if self.engine.current_price >= self.engine.limit_up:
                self.behavior_stats["limit_up_orders"] += 1
                self.behavior_stats["limit_up_buy" if spec["side"] == "BUY"
                                    else "limit_up_sell"] += 1
                self.behavior_stats[f"limit_up_{account.persona}"] += 1
            elif self.engine.current_price <= self.engine.limit_down:
                self.behavior_stats["limit_down_orders"] += 1
                self.behavior_stats["limit_down_buy" if spec["side"] == "BUY"
                                    else "limit_down_sell"] += 1
                self.behavior_stats[f"limit_down_{account.persona}"] += 1
            if trades:
                self.behavior_stats["filled_qty"] += sum(t["qty"] for t in trades)
            self.persona_actions[account.persona] += 1

        # 收盘/盘中处于涨跌停的 tick 数
        if self.engine.current_price >= self.engine.limit_up:
            self.behavior_stats["limit_up_ticks"] += 1
        elif self.engine.current_price <= self.engine.limit_down:
            self.behavior_stats["limit_down_ticks"] += 1

        # 3) 挂单总量上限：超过后撤销最老的一批，避免订单簿无限膨胀
        if len(self.engine.orders) > cfg.max_open_orders:
            stale = list(self.engine.orders.keys())[:cfg.stale_cancel_per_tick]
            for order_id in stale:
                if self.engine.cancel_order(order_id):
                    self.behavior_stats["cancel"] += 1
                    self.behavior_stats["stale_cancel"] += 1

    def _manage_orders(self, key: str, account: TradingAccount, persona, ctx: MarketContext) -> None:
        orders = self.engine.open_orders_for(key)
        if not orders:
            return
        current = float(self.engine.current_price)
        stale = [order for order in orders
                 if abs(float(order.price) - current) / current > self.config.stale_order_pct]
        if stale and self.rng.random() < 0.75:
            order = self.rng.choice(stale)
        else:
            order = self.rng.choice(orders)
        self.behavior_stats["manage"] += 1
        if self.rng.random() < persona.chase_p:
            side, remaining = order.side, order.remaining
            self.engine.cancel_order(order.order_id)
            self.behavior_stats["cancel"] += 1
            spec = self.trading_model.quote_for_order(account, self.engine, ctx, side, remaining)
            if not spec:
                return
            new_order, _trades = self.engine.submit_order(spec["side"], spec["price"],
                                                          spec["quantity"], key)
            if new_order is not None:
                self.behavior_stats["chase"] += 1
                self.behavior_stats["orders"] += 1
        else:
            self.engine.cancel_order(order.order_id)
            self.behavior_stats["cancel"] += 1

    def _update_sentiment(self, tick_return: float) -> None:
        cfg = self.config
        idx_day = self.index.day_change_pct
        idx_trend = self.index.trend_pct()
        stock_day = 0.0
        if self.engine is not None and self.engine.open_price:
            stock_day = float((self.engine.current_price - self.engine.open_price)
                              / self.engine.open_price * 100)
        base = clip(0.6 * clip(idx_day / 0.20) + 0.4 * clip(idx_trend / 0.15)
                    + 0.3 * clip(stock_day / 3.0))
        self.sentiment = self.sentiment * cfg.sentiment_decay + base * (1.0 - cfg.sentiment_decay)

        if self.news is None and self.rng.random() < cfg.news_prob_per_tick:
            direction = 1 if self.rng.random() < 0.5 else -1
            text = "利好" if direction > 0 else "利空"
            self.news = {"text": text, "dir": direction,
                         "strength": cfg.news_strength,
                         "remaining": cfg.news_decay_ticks,
                         "total": cfg.news_decay_ticks}
            self.sentiment = clip(self.sentiment + direction * cfg.news_strength)
            self.behavior_stats["news"] += 1
            progress = self._progress()
            self.news_log.append({"text": text, "progress": round(progress, 3)})

        if self.news is not None:
            self.news["remaining"] -= 1
            self.sentiment = clip(self.sentiment
                                  + self.news["dir"] * cfg.news_drift_per_tick)
            if self.news["remaining"] <= 0:
                self.news = None
        self.sentiment = clip(self.sentiment)

    def _progress(self) -> float:
        engine = self.engine
        if engine is None or engine.sim_start is None or engine.sim_time is None:
            return 0.0
        total = (engine.sim_end - engine.sim_start).total_seconds()
        if total <= 0:
            return 0.0
        return clip((engine.sim_time - engine.sim_start).total_seconds() / total, 0.0, 1.0)

    def _build_context(self) -> MarketContext:
        engine = self.engine
        price = engine.current_price
        open_price = engine.open_price
        stock_day = float((price - open_price) / open_price * 100) if open_price else 0.0
        stock_trend = 0.0
        n = self.config.index_trend_ticks
        if len(engine.price_path) > n:
            start = engine.price_path[-1 - n]["close"]
            if start:
                stock_trend = (float(price) - start) / start * 100
        progress = self._progress()
        amplitude = 0.0
        if open_price:
            amplitude = float((engine.high_price - engine.low_price) / open_price * 100)
        volatility = clip(amplitude / 2.0, 0.0, 1.0)
        attention = clip(abs(self.index.day_change_pct) / 0.2
                         + abs(stock_day) / 2.0
                         + (0.5 if self.news else 0.0), 0.0, 1.0)
        return MarketContext(
            progress=progress,
            activity=self.trading_model.activity_at(progress),
            index_level=self.index.level,
            index_tick_return_pct=self.index.last_return * 100,
            index_day_change_pct=self.index.day_change_pct,
            index_trend_pct=self.index.trend_pct(),
            stock_day_change_pct=stock_day,
            stock_trend_pct=stock_trend,
            sentiment=self.sentiment,
            news_text=self.news["text"] if self.news else "",
            attention=attention,
            volatility=volatility,
        )

    def close_market(self) -> None:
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
            "index_close": round(self.index.level, 2),
            "index_change_pct": round(self.index.day_change_pct, 2),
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
        personas = Counter(account.persona for account in self.accounts.values())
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
            "index": self.index.snapshot(),
            "sentiment": round(self.sentiment, 3),
            "news": self.news["text"] if self.news else "",
            "personas": dict(personas),
            "behavior": dict(self.behavior_stats),
        }

    # ------------------------------------------------------------------ 存档
    def save(self, path: Optional[str] = None) -> str:
        cfg = self.config
        target = Path(path) if path else Path(cfg.save_file)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "wb") as f:
            pickle.dump({
                "version": 3,
                "date_index": self.date_index,
                "date_array": self.date_array,
                "accounts": self.accounts,
                "master_id": str(self.master_account.user_id) if self.master_account else None,
                "last_close": self.last_close,
                "daily_summary": self.daily_summary,
                "index_level": self.index.level,
                "sentiment": self.sentiment,
                "news_log": self.news_log,
                "config": cfg,
            }, f, protocol=pickle.HIGHEST_PROTOCOL)
        return str(target)

    def load(self, path: Optional[str] = None) -> bool:
        """读取存档（账户、进度、指数、情绪）。成功返回 True。"""
        target = Path(path) if path else self._data_path(self.config.save_file)
        if target is None or not Path(target).exists():
            return False
        with open(target, "rb") as f:
            data = pickle.load(f)
        self._restore(data)
        return True

    def _restore(self, data: dict) -> None:
        self.date_index = data.get("date_index", self.date_index)
        self.date_array = data.get("date_array", [])
        self.accounts = data.get("accounts", {})
        master_id = data.get("master_id")
        self.master_account = self.accounts.get(str(master_id)) if master_id else None
        self.last_close = data.get("last_close", self.config.open_price)
        self.daily_summary = data.get("daily_summary", [])
        self.index.level = float(data.get("index_level", self.index.level))
        self.sentiment = float(data.get("sentiment", 0.0))
        self.news_log = data.get("news_log", [])
        self.ai_accounts_keys = [key for key in self.accounts.keys()
                                 if not self.master_account or key != str(self.master_account.user_id)]

    def _load_saved_data(self) -> None:
        path = self._data_path(self.config.save_file)
        if path is None:
            return
        with open(path, "rb") as f:
            self._restore(pickle.load(f))

    def destroy_market(self) -> str:
        return self.save()
