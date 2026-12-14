"""Shared helpers for the Cowboy audit. Read-only w.r.t. project source.

NOTE: never imports MainUI and never calls ShareMarket.destroy_market, so no
project file (data.pkl/config.pkl/accounts.pkl) is written.
"""
import os
import sys
from decimal import Decimal

SRC = r"C:\private\Work\Cowboy\src"
if SRC not in sys.path:
    sys.path.insert(0, SRC)
os.chdir(SRC)  # scripts use relative paths (data.pkl/config.pkl) internally
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def new_engine(open_price="7.22"):
    from DealMaker import StockMatchingEngine
    return StockMatchingEngine(open_price=Decimal(open_price))


def new_account(cash="1000000", stocks=0):
    from TradingAccount import TradingAccount
    return TradingAccount(Decimal(cash), stocks)


def attach(engine, accounts):
    engine.set_accounts({str(a.user_id): a for a in accounts})


def snap(acc):
    return {
        "cash": acc.cash,
        "freeze_cash": acc.freeze_cash,
        "tradable": acc.tradable_stocks,
        "untradable": acc.untradable_stocks,
        "freeze_stock": acc.freeze_stock,
        "total_shares": acc.tradable_stocks + acc.untradable_stocks + acc.freeze_stock,
        "total_money": acc.cash + acc.freeze_cash,
        "portfolio": acc.get_portfolio_value(Decimal("7.22")),
    }


def fmt(acc):
    s = snap(acc)
    return ("cash={cash} fcash={freeze_cash} trad={tradable} untrad={untradable} "
            "fstock={freeze_stock} shares={total_shares} money={total_money}").format(**s)


def book_orders(engine):
    """Return set of order ids physically present in bids/asks deques."""
    ids = set()
    for d in engine.bids.values():
        for o in d:
            ids.add(o.order_id)
    for d in engine.asks.values():
        for o in d:
            ids.add(o.order_id)
    return ids


def leaked_orders(engine):
    """Orders still tracked in engine.orders but absent from the book."""
    in_book = book_orders(engine)
    return [o for oid, o in engine.orders.items() if oid not in in_book]
