"""Alpaca PAPER trading connection.

Safety:
  - Only paper keys are accepted (Alpaca paper keys start with "PK"); live keys are refused.
  - The client is always created with paper=True and the endpoint is verified.
  - Credentials come from the macOS Keychain (or environment variables) and are never
    printed or logged.
"""
import os
import subprocess
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from alpaca.common.enums import BaseURL
from alpaca.data.enums import Adjustment, DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, QueryOrderStatus, TimeInForce
from alpaca.trading.requests import GetCalendarRequest, GetOrdersRequest, MarketOrderRequest

ET = ZoneInfo("America/New_York")

KEY_SERVICE, SECRET_SERVICE = "alpaca-paper-key", "alpaca-paper-secret"
SETUP_HELP = f"""Store your Alpaca PAPER keys in the macOS Keychain (you'll be prompted to paste each one):
  security add-generic-password -a "$USER" -s {KEY_SERVICE} -w
  security add-generic-password -a "$USER" -s {SECRET_SERVICE} -w"""


class BrokerError(RuntimeError):
    pass


def _keychain(service):
    r = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def load_credentials():
    key = os.environ.get("ALPACA_PAPER_KEY") or _keychain(KEY_SERVICE)
    secret = os.environ.get("ALPACA_PAPER_SECRET") or _keychain(SECRET_SERVICE)
    if not key or not secret:
        raise BrokerError("No Alpaca paper credentials found.\n" + SETUP_HELP)
    if not key.startswith("PK"):
        raise BrokerError("Refusing to connect: the stored key is not a paper-trading key "
                          "(Alpaca paper keys start with 'PK'). Live trading is not enabled.")
    return key, secret


def to_alpaca(ticker):
    return ticker.replace("-", ".")      # BRK-B (Yahoo) -> BRK.B (Alpaca)


def from_alpaca(symbol):
    return symbol.replace(".", "-")


class PaperBroker:
    def __init__(self, client=None, data_client=None):
        if client is None:
            key, secret = load_credentials()
            client = TradingClient(key, secret, paper=True)
            if client._base_url != BaseURL.TRADING_PAPER:
                raise BrokerError("Client is not pointed at the paper endpoint; refusing.")
            data_client = data_client or StockHistoricalDataClient(key, secret)
        self.client, self.data_client = client, data_client

    def last_session(self, settle_minutes=15):
        """Date of the most recent trading session that closed at least `settle_minutes` ago."""
        now = pd.Timestamp(self.client.get_clock().timestamp).tz_convert(ET).tz_localize(None)
        days = self.client.get_calendar(GetCalendarRequest(start=(now - timedelta(days=10)).date(),
                                                           end=now.date()))
        done = [pd.Timestamp(d.date) for d in days
                if pd.Timestamp(d.close) + timedelta(minutes=settle_minutes) <= now]
        return max(done)

    def daily_bars(self, tickers, day):
        """Consolidated (SIP) daily open, close and volume for one session, indexed by Yahoo-style ticker."""
        if self.data_client is None:
            return pd.DataFrame(columns=["open", "close", "volume"])
        start = datetime(day.year, day.month, day.day, tzinfo=ET)
        frames = []
        tickers = list(tickers)
        # No `end`: the free plan rejects any request window that reaches the last 15 minutes.
        # SIP (all exchanges) first; IEX-only as a fallback if SIP is refused.
        for feed in (DataFeed.SIP, DataFeed.IEX):
            try:
                for i in range(0, len(tickers), 200):
                    req = StockBarsRequest(symbol_or_symbols=[to_alpaca(t) for t in tickers[i:i + 200]],
                                           timeframe=TimeFrame.Day, start=start, feed=feed,
                                           adjustment=Adjustment.ALL)
                    df = self.data_client.get_stock_bars(req).df
                    if len(df):
                        frames.append(df.reset_index())
                break
            except Exception:
                frames = []
        if not frames:
            return pd.DataFrame(columns=["open", "close", "volume"])
        bars = pd.concat(frames)
        bars = bars[bars["timestamp"].dt.tz_convert(ET).dt.date == day.date()]
        bars["ticker"] = bars["symbol"].map(from_alpaca)
        return bars.set_index("ticker")[["open", "close", "volume"]]

    def account(self):
        a = self.client.get_account()
        if a.trading_blocked or a.account_blocked:
            raise BrokerError("Alpaca reports this account is blocked from trading.")
        return {"equity": float(a.equity), "cash": float(a.cash), "buying_power": float(a.buying_power),
                "status": str(a.status), "account": f"…{str(a.account_number)[-4:]}"}

    def positions(self):
        return {from_alpaca(p.symbol): {"qty": float(p.qty), "avg_entry_price": float(p.avg_entry_price),
                                        "current_price": float(p.current_price),
                                        "market_value": float(p.market_value)}
                for p in self.client.get_all_positions()}

    def open_orders(self):
        return [{"symbol": from_alpaca(o.symbol), "side": str(o.side), "qty": o.qty, "notional": o.notional,
                 "submitted_at": o.submitted_at, "id": str(o.id)}
                for o in self.client.get_orders(GetOrdersRequest(status=QueryOrderStatus.OPEN))]

    def closed_orders(self, after):
        """Orders that finished (filled, canceled, expired, rejected) since `after` (a datetime)."""
        req = GetOrdersRequest(status=QueryOrderStatus.CLOSED, after=after, limit=500)
        return [{"symbol": from_alpaca(o.symbol), "side": str(getattr(o.side, "value", o.side)),
                 "status": str(getattr(o.status, "value", o.status)),
                 "filled_qty": float(o.filled_qty or 0),
                 "filled_avg_price": float(o.filled_avg_price) if o.filled_avg_price else None,
                 "filled_at": o.filled_at, "client_order_id": o.client_order_id}
                for o in self.client.get_orders(req)]

    def clock(self):
        c = self.client.get_clock()
        return {"is_open": c.is_open, "next_open": c.next_open, "next_close": c.next_close}

    def tradable(self, ticker):
        a = self.client.get_asset(to_alpaca(ticker))
        return bool(a.tradable and a.fractionable)

    def buy_notional(self, ticker, notional, client_order_id):
        return self.client.submit_order(MarketOrderRequest(
            symbol=to_alpaca(ticker), notional=round(notional, 2), side=OrderSide.BUY,
            time_in_force=TimeInForce.DAY, client_order_id=client_order_id))

    def sell_qty(self, ticker, qty, client_order_id):
        return self.client.submit_order(MarketOrderRequest(
            symbol=to_alpaca(ticker), qty=qty, side=OrderSide.SELL,
            time_in_force=TimeInForce.DAY, client_order_id=client_order_id))

    def close(self, ticker):
        return self.client.close_position(to_alpaca(ticker))
