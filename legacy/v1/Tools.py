from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timedelta

class UtilTools:

    @staticmethod
    def to_decimal_rounded(x, places='0.00'):
        """
        将 float 转为 Decimal 并按指定小数位四舍五入
        places: '0.00' → 两位；'0.000' → 三位
        """
        return Decimal(str(x)).quantize(Decimal(places), rounding=ROUND_HALF_UP)

    @staticmethod
    def generate_dates(length: int, start_date) -> list:
        """
        生成从 start_date 开始的连续 length 个自然日（包含周末）

        参数:
            length: int - 要生成的日期数量
            start_date: str 或 datetime - 起始日期（例如 "2025-01-01"）

        返回:
            list[str] - 格式为 'YYYY-MM-DD' 的日期列表
        """
        if isinstance(start_date, str):
            current = datetime.strptime(start_date, '%Y-%m-%d')
        else:
            current = start_date

        result = []
        for i in range(length):
            result.append(current.strftime('%Y-%m-%d'))
            current += timedelta(days=1)

        return result