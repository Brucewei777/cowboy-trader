# -*- coding: utf-8 -*-
"""通用工具：Decimal 取整、交易日生成。"""
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP


class UtilTools:

    @staticmethod
    def to_decimal_rounded(x, places="0.00") -> Decimal:
        """将 float 转为 Decimal 并按指定小数位四舍五入。"""
        return Decimal(str(x)).quantize(Decimal(places), rounding=ROUND_HALF_UP)

    @staticmethod
    def generate_dates(length: int, start_date) -> list:
        """生成从 start_date 开始的连续 length 个自然日（旧接口，含周末）。"""
        current = (datetime.strptime(start_date, "%Y-%m-%d")
                   if isinstance(start_date, str) else start_date)
        result = []
        for _ in range(length):
            result.append(current.strftime("%Y-%m-%d"))
            current += timedelta(days=1)
        return result

    @staticmethod
    def generate_trading_dates(length: int, start_date) -> list:
        """生成从 start_date 开始的连续 length 个交易日（跳过周六/周日）。"""
        current = (datetime.strptime(start_date, "%Y-%m-%d")
                   if isinstance(start_date, str) else start_date)
        result = []
        while len(result) < length:
            if current.weekday() < 5:
                result.append(current.strftime("%Y-%m-%d"))
            current += timedelta(days=1)
        return result
