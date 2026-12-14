# -*- coding: utf-8 -*-
"""全市场跑一个模拟日：守恒性 / 负数 / 成交活跃度 / 时间轴 / 单位一致性。"""
import os
import sys
import time
import builtins
from decimal import Decimal

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
BASE = r'C:\private\Work\Cowboy\src'
sys.path.insert(0, BASE)
os.chdir(BASE)

from PySide6.QtWidgets import QApplication
app = QApplication([])

_real_print = builtins.print
STATS = {'buy_fail': 0, 'buy_ok': 0, 'sell_fail': 0, 'sell_ok': 0, 'suppressed': 0}


def _filtered_print(*a, **k):
    if a and isinstance(a[0], str):
        s = a[0]
        if s.startswith('买入失败'):
            STATS['buy_fail'] += 1
            STATS['suppressed'] += 1
            return
        if s.startswith('卖出失败'):
            STATS['sell_fail'] += 1
            STATS['suppressed'] += 1
            return
        if s.startswith('卖出成功'):
            STATS['sell_ok'] += 1
            STATS['suppressed'] += 1
            return
    _real_print(*a, **k)


builtins.print = _filtered_print

from Market import ShareMarket          # noqa: E402
import TradingAccount as TA             # noqa: E402

_orig_buy = TA.TradingAccount.buy
_orig_sell = TA.TradingAccount.sell


def _buy(self, symbol, quantity, price, engine):
    ok = _orig_buy(self, symbol, quantity, price, engine)
    STATS['buy_ok' if ok else 'buy_fail'] += 1
    return ok


def _sell(self, symbol, quantity, price, engine):
    ok = _orig_sell(self, symbol, quantity, price, engine)
    STATS['sell_ok' if ok else 'sell_fail'] += 1
    return ok


TA.TradingAccount.buy = _buy
TA.TradingAccount.sell = _sell


def totals(accounts):
    money = Decimal('0')
    stock = 0
    neg = {k: 0 for k in ['cash', 'freeze_cash', 'tradable_stocks', 'untradable_stocks', 'freeze_stock']}
    for a in accounts.values():
        money += a.cash + a.freeze_cash
        stock += a.tradable_stocks + a.untradable_stocks + a.freeze_stock
        for k in neg:
            if getattr(a, k) < 0:
                neg[k] += 1
    return money, stock, neg


def sep(t):
    _real_print('\n' + '=' * 72)
    _real_print(t)
    _real_print('=' * 72)


t0 = time.time()
market = ShareMarket()
market.build_market(Decimal('7.05'))
_init_cost = time.time() - t0

sep('初始化')
_real_print('QApplication + 市场初始化耗时: %.1f 秒' % _init_cost)
_real_print('账户数: %d（含 master）' % len(market.accounts))
_real_print('AI 账户数: %d' % len(market.ai_accounts_keys))
_real_print('引擎开盘价 current=%s close=%s' % (market.engine.current_price, market.engine.close_price))
_real_print('engine.time_span =', market.engine.time_span, '分钟 (= UI 里一天的时长)')
_real_print('Pareto 分配的 AI 总股本: %s 股' % (market.total_shares * 100))
_real_print('master: cash=%s tradable_stocks=%s' % (market.master_account.cash, market.master_account.tradable_stocks))

base_money, base_stock, neg0 = totals(market.accounts)
_real_print('开盘全市场：货币合计=%s 股票合计=%s' % (f'{base_money:,.2f}', f'{base_stock:,}'))
_real_print('开盘负数账户统计：', neg0)

# 统计 AI 现金/持仓分布，判断现金是否远超股票市值
cash_list = sorted(float(a.cash + a.freeze_cash) for a in market.accounts.values())
stock_list = sorted(a.tradable_stocks + a.untradable_stocks + a.freeze_stock for a in market.accounts.values())
_real_print('AI 现金分位: min=%.0f p50=%.0f p90=%.0f p99=%.0f max=%.0f' % (
    cash_list[0], cash_list[len(cash_list) // 2], cash_list[int(len(cash_list) * .9)],
    cash_list[int(len(cash_list) * .99)], cash_list[-1]))
_real_print('AI 持股分位: min=%d p50=%d p90=%d p99=%d max=%d' % (
    stock_list[0], stock_list[len(stock_list) // 2], stock_list[int(len(stock_list) * .9)],
    stock_list[int(len(stock_list) * .99)], stock_list[-1]))
_mktval = Decimal(int(base_stock)) * Decimal('7.05')
_real_print('全市场货币合计 / 股票市值 = %s / %s = %.1f 倍' % (
    f'{base_money:,.0f}', f'{_mktval:,.0f}', float(base_money) / float(_mktval)))

# 插桩：统计被引擎丢弃的主动单剩余
eng = market.engine
dropped = {'calls': 0, 'count': 0, 'qty': 0, 'filled': 0}


def wrapped_add_limit_order(side, price, quantity, user_id):
    tr = _orig_add(side, price, quantity, user_id)
    dropped['calls'] += 1
    dropped['filled'] += sum(t['qty'] for t in tr)
    oid = '%06d' % eng.next_order_id
    o = eng.orders.get(oid)
    if o is not None and o.quantity > 0:
        in_book = any(o is x for d in eng.bids.values() for x in d) or \
                  any(o is x for d in eng.asks.values() for x in d)
        if not in_book:
            dropped['count'] += 1
            dropped['qty'] += o.quantity
    return tr


_orig_add = eng.add_limit_order
eng.add_limit_order = wrapped_add_limit_order

sep('跑 300 个 tick（每 tick 随机 3 个 AI 账户决策；UI 每 800ms 一 tick）')
prices = [eng.current_price]
for i in range(300):
    market.run_market()
    prices.append(eng.current_price)
    if (i + 1) % 100 == 0:
        _real_print('tick %3d | price=%-6s trades=%-5d 买%2d档 卖%2d档'
                    % (i + 1, eng.current_price, len(eng.trades), len(eng.bids), len(eng.asks)))

_move = sum(1 for i in range(1, len(prices)) if prices[i] != prices[i - 1])
_real_print('价格路径: start=%s end=%s min=%s max=%s 变动次数=%d/300'
            % (prices[0], prices[-1], min(prices), max(prices), _move))
_real_print('成交笔数=%d 成交量=%d 股' % (len(eng.trades), sum(t['qty'] for t in eng.trades)))
_real_print('交易调用统计：', STATS)
_real_print('add_limit_order 调用=%d 成交=%d 股；被丢弃的主动单剩余：%d 笔 / %d 股'
            % (dropped['calls'], dropped['filled'], dropped['count'], dropped['qty']))
_real_print('订单簿：', {'bids': {str(k): sum(o.quantity for o in v) for k, v in eng.bids.items()},
                       'asks': {str(k): sum(o.quantity for o in v) for k, v in eng.asks.items()}})
_real_print('当前价 / 最高 / 最低 / 成交量:', eng.current_price, eng.high_price, eng.low_price, eng.vol)

money1, stock1, neg1 = totals(market.accounts)
_real_print('盘中全市场：货币=%s (delta=%s) 股票=%s (delta=%d)'
            % (f'{money1:,.2f}', f'{money1 - base_money:,.2f}', f'{stock1:,}', stock1 - base_stock))
_real_print('盘中负数账户统计：', neg1)

# ------------------------- 收盘结算 -------------------------
sep('调用 close_market()（先 settle_accounts 再 engine.settlement）')
market.close_market()
money2, stock2, neg2 = totals(market.accounts)
_real_print('收盘全市场：货币=%s (delta=%s) 股票=%s (delta=%d)'
            % (f'{money2:,.2f}', f'{money2 - base_money:,.2f}', f'{stock2:,}', stock2 - base_stock))
_real_print('收盘负数账户统计：', neg2)
_frozen_cash = sum(1 for a in market.accounts.values() if a.freeze_cash != 0)
_frozen_stock = sum(1 for a in market.accounts.values() if a.freeze_stock != 0)
_real_print('收盘后仍非零 freeze_cash 账户数=%d，freeze_stock 账户数=%d（应都为 0）'
            % (_frozen_cash, _frozen_stock))
_neg_freeze_stock = sum(1 for a in market.accounts.values() if a.freeze_stock < 0)
_real_print('收盘后 freeze_stock 为负的账户数=%d' % _neg_freeze_stock)

# ------------------------- 时间轴 / 单位 -------------------------
sep('日内时间轴（1000ms 一 tick，2 分钟一天）')
market.engine.initialize_data()
_real_print('time_array 初始长度 =', len(market.engine.time_array), '内容 =', market.engine.time_array)
for _ in range(3):
    df = market.engine.get_intra_day_price()
    _real_print('分时 DataFrame 行数=%d，索引=%s' % (len(df), list(df['day'])))
    time.sleep(0.3)

sep('K 线数据单位一致性（历史 vs 引擎生成）')
import pandas as pd
_hist = pd.read_pickle(os.path.join(BASE, 'original_data.pkl'))
_run = pd.read_pickle(os.path.join(BASE, 'running_data.pkl'))
_real_print('历史最后一行:')
_real_print(_hist.tail(1).to_string())
_real_print('运行数据最后一行（程序追加的模拟日）:')
_real_print(_run.tail(1).to_string())
_k = market.engine.intraday_kline
_real_print('引擎 intraday_kline：', {k2: str(v) for k2, v in _k.items()})
_real_print('注意：涨跌幅 历史为百分数(%)、引擎为小数比例；Volume 历史为手、引擎为股')

builtins.print = _real_print
_real_print('\n完成。')
