# -*- coding: utf-8 -*-
"""大盘指数：每个 tick 按配置幅度均匀随机变化（默认 ±0.02%）。

指数只作为「市场环境/情绪」提供给 AI 与界面展示，不反向强制个股价格；
个股价格仍完全由订单簿撮合产生。
"""
from __future__ import annotations

import random
from typing import Dict, List, Optional

from config import MarketConfig


class MarketIndex:
    """一条大盘指数曲线。"""

    def __init__(self, config: Optional[MarketConfig] = None, rng: Optional[random.Random] = None):
        self.config = config or MarketConfig()
        self.rng = rng or random.Random(self.config.seed + 7)
        self.level: float = float(self.config.index_base)
        self.open: float = self.level
        self.high: float = self.level
        self.low: float = self.level
        self.prev_close: float = self.level
        self.last_return: float = 0.0        # 本 tick 对数式收益率（小数）
        self.path: List[Dict] = []           # [{'day': timestamp, 'close': level}, ...]

    # ------------------------------------------------------------------ 生命周期
    def start_day(self) -> None:
        """新交易日：以上一交易日收盘为今日开盘。"""
        self.prev_close = self.level
        self.open = self.level
        self.high = self.level
        self.low = self.level
        self.last_return = 0.0
        self.path = [{"day": None, "close": self.level}]

    def tick(self, timestamp=None) -> float:
        """推进一个 tick：在 ±index_tick_pct 内均匀变化，返回本次收益率。"""
        ret = self.rng.uniform(-self.config.index_tick_pct, self.config.index_tick_pct)
        self.last_return = ret
        self.level *= (1.0 + ret)
        if self.level > self.high:
            self.high = self.level
        if self.level < self.low:
            self.low = self.level
        self.path.append({"day": timestamp, "close": self.level})
        return ret

    # ------------------------------------------------------------------ 统计
    @property
    def day_change(self) -> float:
        return self.level - self.open

    @property
    def day_change_pct(self) -> float:
        return self.day_change / self.open * 100 if self.open else 0.0

    def trend_pct(self, ticks: Optional[int] = None) -> float:
        """最近 N 个 tick 的涨跌幅（%）。"""
        n = ticks or self.config.index_trend_ticks
        if len(self.path) < 2:
            return 0.0
        start_idx = max(0, len(self.path) - 1 - n)
        start = self.path[start_idx]["close"]
        return (self.level - start) / start * 100 if start else 0.0

    def snapshot(self) -> Dict:
        return {
            "level": round(self.level, self.config.index_display_digits),
            "change": round(self.day_change, self.config.index_display_digits),
            "change_pct": round(self.day_change_pct, 2),
            "high": round(self.high, self.config.index_display_digits),
            "low": round(self.low, self.config.index_display_digits),
        }
