# -*- coding: utf-8 -*-
"""最小场景验证撮合/账户记账缺陷（不依赖 GUI）。"""
import sys
from decimal import Decimal

BASE = r'C:\private\Work\Cowboy\src'
sys.path.insert(0, BASE)

from DealMaker import StockMatchingEngine
from TradingAccount import TradingAccount


def sep(t):
    print('\n' + '=' * 72)
    print(t)
    print('=' * 72)


def book(eng):
    return {
        'bids': {str(k): sum(o.quantity for o in v) for k, v in eng.bids.items()},
        'asks': {str(k): sum(o.quantity for o in v) for k, v in eng.asks.items()},
    }


# ---------------------------------------------------------------- 场景 1
sep('场景1：主动单穿多档，剩余量计算错误 -> 剩余股数被丢弃')
eng = StockMatchingEngine(Decimal('7.22'))
accs = {}
for u in ['b1', 'b2', 'b3', 's1']:
    a = TradingAccount(Decimal('1000000'), 10000)
    accs[str(a.user_id)] = a
eng.set_accounts(accs)
# 用 uuid 不好对照，直接建立 名字->account 的映射
named = {}
for name in ['b1', 'b2', 'b3', 's1']:
    a = TradingAccount(Decimal('1000000'), 10000)
    named[name] = a
    accs[str(a.user_id)] = a
eng.set_accounts({str(named[k].user_id): named[k] for k in named})
for name, p in [('b1', '7.10'), ('b2', '7.05'), ('b3', '7.00')]:
    eng.add_limit_order('BUY', Decimal(p), 30, str(named[name].user_id))
print('三档被动买单挂入后：', book(eng))
tr = eng.add_limit_order('SELL', Decimal('6.90'), 100, str(named['s1'].user_id))
filled = sum(t['qty'] for t in tr)
print(f'主动卖 100 股 @6.90 -> 成交 {filled} 股，{len(tr)} 笔')
print('成交明细：', [(str(t['price']), t['qty'], t['trade_id']) for t in tr])
print('成交后订单簿：', book(eng))
left = sum(o.quantity for v in eng.asks.values() for o in v)
print(f'实际挂进卖盘的量 = {left}，应有剩余 = {100 - filled}  (若两者都不等于 100-filled 则证明被丢弃)')
s1_order = [o for o in eng.orders.values() if o.user_id == str(named['s1'].user_id)]
print('s1 的订单对象：', [(o.order_id, o.side, str(o.price), o.quantity) for o in s1_order])
print('s1 账户：freeze_stock =', named['s1'].freeze_stock, '（若卖单剩余 30 股没进订单簿，这 30 股永远不会解冻）')

# ---------------------------------------------------------------- 场景 2
sep('场景2：被动卖单成交时 tradable_stocks 被重复扣减（股票凭空消失）')
eng = StockMatchingEngine(Decimal('7.22'))
S = TradingAccount(Decimal('100000'), 1000)
B = TradingAccount(Decimal('100000'), 0)
eng.set_accounts({str(S.user_id): S, str(B.user_id): B})
# 模拟 TradingAccount.sell(): 先冻结 -> 挂卖单 1 手(100 股) @7.30
eng.add_limit_order('SELL', Decimal('7.30'), 100, str(S.user_id))
S.tradable_stocks -= 100
S.freeze_stock += 100
print('挂单后 seller: tradable=%d freeze_stock=%d (总持仓应为 1000)' % (S.tradable_stocks, S.freeze_stock))
# 模拟 TradingAccount.buy(): 主动买 1 手 @7.40 打到卖一
tr = eng.add_limit_order('BUY', Decimal('7.40'), 100, str(B.user_id))
print('撮合成交：', [(str(t['price']), t['qty']) for t in tr])
print('成交后 seller: tradable=%d untradable=%d freeze_stock=%d cash=%s'
      % (S.tradable_stocks, S.untradable_stocks, S.freeze_stock, S.cash))
print('正确结果应为：tradable=900 untradable=0 freeze_stock=0 cash=100000+730')
print('seller 总持仓 =', S.tradable_stocks + S.untradable_stocks + S.freeze_stock, '（应为 900）')

# ---------------------------------------------------------------- 场景 3
sep('场景3：close_market 结算顺序错误（先 settle_accounts 再 engine.settlement）')
eng = StockMatchingEngine(Decimal('7.22'))
S = TradingAccount(Decimal('100000'), 1000)
B = TradingAccount(Decimal('100000'), 0)
eng.set_accounts({str(S.user_id): S, str(B.user_id): B})
eng.add_limit_order('SELL', Decimal('7.30'), 100, str(S.user_id))
S.tradable_stocks -= 100
S.freeze_stock += 100
eng.add_limit_order('BUY', Decimal('6.90'), 100, str(B.user_id))
B.cash -= Decimal('690')
B.freeze_cash += Decimal('690')
print('收盘前 seller: tradable=%d freeze=%d | buyer: cash=%s freeze_cash=%s'
      % (S.tradable_stocks, S.freeze_stock, B.cash, B.freeze_cash))
S.settle_accounts()
B.settle_accounts()
eng.settlement()
print('收盘后 seller: tradable=%d untradable=%d freeze_stock=%d cash=%s'
      % (S.tradable_stocks, S.untradable_stocks, S.freeze_stock, S.cash))
print('收盘后 buyer : cash=%s freeze_cash=%s' % (B.cash, B.freeze_cash))
print('正确结果：seller tradable=1000 freeze=0；buyer cash=100000 freeze_cash=0')

# ---------------------------------------------------------------- 场景 4
sep('场景4：同价 FIFO / 价格优先')
eng = StockMatchingEngine(Decimal('7.22'))
named = {}
for n in ['s1', 's2', 's3']:
    named[n] = TradingAccount(Decimal('100000'), 1000)
eng.set_accounts({str(named[n].user_id): named[n] for n in named})
eng.add_limit_order('SELL', Decimal('7.30'), 100, str(named['s1'].user_id))
eng.add_limit_order('SELL', Decimal('7.30'), 100, str(named['s2'].user_id))
eng.add_limit_order('SELL', Decimal('7.29'), 100, str(named['s3'].user_id))
tr = eng.add_limit_order('BUY', Decimal('7.31'), 150, str(named['s1'].user_id))
print('买入 150 股 -> 成交：', [(str(t['price']), t['qty'], t['sell_id']) for t in tr])
print('预期：先成交 7.29 的 s3 100 股，再成交 7.30 的 s1 50 股（FIFO）')

# ---------------------------------------------------------------- 场景 5
sep('场景5：第 6 档及以下对手价能否成交（_update_price_heaps 只保留 5 档）')
eng = StockMatchingEngine(Decimal('7.22'))
named = {}
for i in range(7):
    named[i] = TradingAccount(Decimal('100000'), 1000)
eng.set_accounts({str(named[i].user_id): named[i] for i in range(7)})
for i in range(7):
    eng.add_limit_order('SELL', Decimal('7.30') + Decimal(i) * Decimal('0.01'), 10, str(named[i].user_id))
print('7 档卖盘：', book(eng)['asks'])
tr = eng.add_limit_order('BUY', Decimal('7.40'), 60, str(named[0].user_id))
print('买 60 股 @7.40 -> 成交', sum(t['qty'] for t in tr), '股，价格', sorted({str(t['price']) for t in tr}))

# ---------------------------------------------------------------- 场景 6
sep('场景6：trade_id 唯一性（多次调用/多档成交）')
ids = []
eng = StockMatchingEngine(Decimal('7.22'))
named = {}
for i in range(4):
    named[i] = TradingAccount(Decimal('100000'), 1000)
eng.set_accounts({str(named[i].user_id): named[i] for i in range(4)})
for i in range(2):
    eng.add_limit_order('SELL', Decimal('7.30'), 10, str(named[i].user_id))
tr = eng.add_limit_order('BUY', Decimal('7.30'), 20, str(named[2].user_id))
ids += [t['trade_id'] for t in tr]
tr2 = eng.add_limit_order('SELL', Decimal('7.00'), 5, str(named[3].user_id))
ids += [t['trade_id'] for t in tr2]
print('全部 trade_id：', ids, '是否唯一：', len(ids) == len(set(ids)))
print('引擎内 trades 长度：', len(eng.trades))
