"""Offline test of trade_alpaca.py against a fake Alpaca client. No keys, no network; a made-up stock list and prices.

Run from the project folder:  .venv/bin/python tests/test_alpaca_offline.py
State and reports go to a temp folder; the real broker_state/ is never touched.
"""
import copy
import os
import socket
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import broker as B  # noqa: E402
import data as D  # noqa: E402
import trade_alpaca as T  # noqa: E402
from alpaca.trading.enums import QueryOrderStatus  # noqa: E402

tmp = tempfile.TemporaryDirectory()
TMP = Path(tmp.name)
T.STATE_DIR, T.REPORT_DIR = TMP / "broker_state", TMP / "reports_alpaca"
T.STATE_PATH = T.STATE_DIR / "state.json"
T.UNIVERSE_REFRESH = False   # tests never re-download the index lists
# Tests pin the risk mode they exercise instead of following risk_modes.yaml's live `active` setting.
_load_mandate, _load_params = T.load_mandate, T.load_params
T.load_mandate = lambda *a, **k: _load_mandate("standard")
T.load_params = lambda *a, **k: _load_params("standard")
REAL_ROOT = T.ROOT
T.ROOT = TMP   # kill-switch test must never create or delete the real project's KILL_SWITCH

# A made-up market until the day before the fake broker's next open. The trader reads it from files, as if it had been
# downloaded before. Every stock rises, the first ones the most, so the trader buys those.
# - The first two have real names, because the mandate excludes ROKU by name, and Alpaca writes BRK-B as BRK.B.
# - S03 moves like S02, except on every 13th day. At that correlation (0.85) Standard buys only one of them, Focused both.
# - There are only 3 sectors, so Standard reaches its limit of 25% for a sector.
# - The first ones also swing the most. Focused must ignore that and aim for the same amount of each.
# - On the last day the mandate still re-ranks daily, so a second run would trade again if nothing stopped it.
DAYS = pd.bdate_range(end="2026-09-29", periods=400)
STOCKS = ["ROKU", "BRK-B", *(f"S{n:02d}" for n in range(2, 40))]
names = D.BENCHMARKS + STOCKS
noise = pd.DataFrame(np.random.default_rng(1).choice([-0.4, 0.4], (len(DAYS), len(names))), index=DAYS, columns=names)
noise["S03"] = noise["S02"]
noise.loc[DAYS[::13], "S03"] *= -1
close = 50 * np.exp(((1 + noise) * np.linspace(0.003, 0.0005, len(names))).cumsum())
volume = close * 0 + 5e6
D.UNIVERSE_PATH, T.RECENT_PRICES = TMP / "universe.csv", TMP / "prices_recent.pkl"
pd.DataFrame({"ticker": STOCKS, "sector": [f"sector {n % 3}" for n in range(len(STOCKS))]}).to_csv(
    D.UNIVERSE_PATH, index=False)
pd.to_pickle((close, volume), T.RECENT_PRICES)
D._last_complete_session = lambda: DAYS[-1]     # so the trader doesn't ask for newer prices


def no_network(*a, **k):
    raise OSError("this test must not use the network")


socket.socket.connect = D.yf.download = no_network      # yfinance doesn't connect through Python's sockets
# Yahoo's data on a company: each one is good enough to buy, and none reports earnings soon.
COMPANY = {"marketCap": 5e10, "sector": "Energy", "operatingMargins": 0.2, "freeCashflow": 1e9, "debtToEquity": 50.0}
D.yf.Ticker = lambda t: NS(info=COMPANY, calendar={})


class FakeClient:
    def __init__(self, cash=100_000.0):
        self.cash, self.pos, self.open, self.closed, self.submitted = cash, {}, [], [], []

    def get_account(self):
        eq = self.cash + sum(p["qty"] * p["px"] for p in self.pos.values())
        return NS(equity=str(eq), cash=str(self.cash), buying_power=str(2 * eq), status="ACTIVE",
                  account_number="PA3XYZ1234", trading_blocked=False, account_blocked=False)

    def get_all_positions(self):
        return [NS(symbol=s, qty=str(p["qty"]), avg_entry_price=str(p["avg"]), current_price=str(p["px"]),
                   market_value=str(p["qty"] * p["px"])) for s, p in self.pos.items()]

    def get_orders(self, req):
        return self.closed if req.status == QueryOrderStatus.CLOSED else self.open

    def get_clock(self):
        return NS(is_open=False, next_open=datetime(2026, 9, 30, 13, 30, tzinfo=timezone.utc), next_close=None,
                  timestamp=datetime.now(timezone.utc))

    def get_calendar(self, req):
        # Sessions = the days of the made-up prices, so no Alpaca data fallback is needed.
        return [NS(date=d.date(), close=datetime(d.year, d.month, d.day, 16, 0)) for d in DAYS[-10:]]

    def get_asset(self, sym):
        return NS(tradable=True, fractionable=True)

    def submit_order(self, req):
        self.submitted.append(req)
        return NS(status="accepted", id="x")

    def close_position(self, sym):
        self.submitted.append(("close", sym))
        return NS(status="accepted", id="y")

    def fill_all(self, prices, gap=0.002):
        """Fill everything at the given prices, buys 0.2% higher / sells 0.2% lower."""
        for r in self.submitted:
            if isinstance(r, tuple):
                p = self.pos.pop(r[1])
                self.cash += p["qty"] * p["px"]
                continue
            sym, is_buy = r.symbol, "buy" in str(r.side).lower()
            px = prices[B.from_alpaca(sym)] * (1 + gap if is_buy else 1 - gap)
            if is_buy:
                q = r.notional / px
                self.cash -= r.notional
                old = self.pos.get(sym)
                if old:
                    old["avg"] = (old["avg"] * old["qty"] + px * q) / (old["qty"] + q)
                    old["qty"] += q
                    old["px"] = px
                else:
                    self.pos[sym] = {"qty": q, "avg": px, "px": px}
            else:
                q = r.qty
                self.pos[sym]["qty"] -= q
                self.cash += q * px
                if self.pos[sym]["qty"] <= 1e-9:
                    del self.pos[sym]
            self.closed.append(NS(symbol=sym, side="buy" if is_buy else "sell", status="filled", filled_qty=q,
                                  filled_avg_price=px, filled_at=None, client_order_id=r.client_order_id))
        self.submitted = []


def args(**kw):
    return NS(**{"check": False, "dry_run": False, "force": False, **kw})


fails = 0


def expect(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name)


# credential guards
os.environ["ALPACA_PAPER_KEY"], os.environ["ALPACA_PAPER_SECRET"] = "AKLIVEKEY", "s"
try:
    B.load_credentials()
    expect("live key refused", False)
except B.BrokerError as e:
    expect("live key refused", "not a paper-trading key" in str(e))
del os.environ["ALPACA_PAPER_KEY"], os.environ["ALPACA_PAPER_SECRET"]

fake = FakeClient()
brk = B.PaperBroker(client=fake, data_client=None)

T.main(args(check=True), broker=brk)
expect("--check submits nothing", not fake.submitted)
T.main(args(dry_run=True), broker=brk)
expect("--dry-run submits nothing and saves no state", not fake.submitted and not T.STATE_PATH.exists())

T.main(args(), broker=brk)
buys = [r for r in fake.submitted if not isinstance(r, tuple)]
expect(f"{len(buys)} buys totalling ${sum(r.notional for r in buys):,.0f} fit in cash",
       sum(r.notional for r in buys) <= 100_000)
expect("every buy <= 10% of equity", all(r.notional <= 10_000 for r in buys))
expect("symbols use Alpaca format", "BRK.B" in {r.symbol for r in buys} and all("-" not in r.symbol for r in buys))

n = len(fake.submitted)
T.main(args(), broker=brk)
expect("same-day rerun is a no-op", len(fake.submitted) == n)

fake.open = [NS(symbol="MU", side="buy", qty=None, notional="5000", submitted_at=None, id="z")]
try:
    T.main(args(force=True), broker=brk)
    expect("open orders block trading", False)
except SystemExit as e:
    expect("open orders block trading", "not stacking" in str(e))
fake.open = []

fake.fill_all(close.iloc[-1].to_dict())
T.main(args(force=True), broker=brk)
st = T.load_state(0, T.STATE_PATH)
expect(f"{len(st['positions'])} positions synced with entry date 2026-09-30",
       st["positions"] and all(p["entry_date"] == pd.Timestamp("2026-09-30") for p in st["positions"].values()))
report = sorted(T.REPORT_DIR.glob("*.md"))[-1].read_text()
expect("report lists yesterday's fills with cost vs that day's close",
       "Filled today" in report and "+0.20% vs that day's close" in report)
expect("execution line compares fills with the backtest's fill price, not the signal close",
       "vs that day's close (the backtest's fill price) +0.20%" in report and "vs signal close" not in report)
real_report = sorted(p for p in T.REPORT_DIR.glob("*.md") if "dry-run" not in p.name)[-1]
before = real_report.read_text()
T.main(args(dry_run=True), broker=brk)
expect("a dry run after the day's real run leaves the real report untouched",
       real_report.read_text() == before and real_report.with_name(real_report.stem + "-dry-run.md").exists())
fills_log = pd.read_csv(T.STATE_DIR / "fills.csv")
expect(f"fills.csv logged {len(fills_log)} fills", len(fills_log) == len(st["positions"]))
T.log_fills(fills_log.to_dict("records"), T.STATE_DIR / "fills.csv")
expect("re-logging the same fills adds nothing", len(pd.read_csv(T.STATE_DIR / "fills.csv")) == len(fills_log))

# fills from the last run's own session were reported by that run; only later sessions count
class StubBroker:
    def closed_orders(self, after):
        mk = lambda sym, ts: {"symbol": sym, "side": "buy", "status": "filled", "filled_qty": 1.0,  # noqa: E731
                              "filled_avg_price": 101.0, "filled_at": ts, "client_order_id": f"id-{sym}"}
        return [mk("OLD", datetime(2026, 9, 30, 13, 31, tzinfo=timezone.utc)),
                mk("NEW", datetime(2026, 10, 1, 13, 31, tzinfo=timezone.utc))]

    def daily_bars(self, tickers, day):
        return pd.DataFrame({"open": [100.0] * len(tickers)}, index=tickers)


px_panel = pd.DataFrame({"OLD": [100.0, 100.0], "NEW": [100.0, 100.0]},
                        index=pd.to_datetime(["2026-09-30", "2026-10-01"]))
f, summ, rows = T.fills_since_last_run(StubBroker(), {"last_run": pd.Timestamp("2026-09-30")}, px_panel)
expect("fills already reported by the previous run are not reported again",
       [r["ticker"] for r in rows] == ["NEW"] and abs(summ["vs_open"] - 0.01) < 1e-9)

# a strategy-held stock that leaves the index stays managed (sold at the next rebalance)
meta = {"positions": {"GONE": {"entry_date": pd.Timestamp("2026-09-01"), "high": 10.0, "last_rank": 5}}}
acct = {"cash": 0.0, "equity": 1000.0}
broker_pos = {"GONE": {"qty": 10.0, "avg_entry_price": 9.0, "current_price": 10.0, "market_value": 100.0},
              "HANDBOUGHT": {"qty": 1.0, "avg_entry_price": 5.0, "current_price": 5.0, "market_value": 5.0}}
synced, unmanaged = T.sync_state(meta, acct, broker_pos, {"AAPL"}, pd.Timestamp("2026-10-01"))
expect("index-removed strategy position stays managed; hand-bought one is left alone",
       "GONE" in synced["positions"] and "HANDBOUGHT" in unmanaged)

# cadence override
m = T.load_mandate()
s = {"last_rebalance": pd.Timestamp("2026-10-01")}
expect("daily override: Oct 2 is a rebalance day", T.is_rebalance_day(s, pd.Timestamp("2026-10-02"), m))
expect("after override: Oct 6 is not (monthly resumes)", not T.is_rebalance_day(s, pd.Timestamp("2026-10-06"), m))
expect("after override: Nov 2 is a rebalance day",
       T.is_rebalance_day({"last_rebalance": pd.Timestamp("2026-10-03")}, pd.Timestamp("2026-11-02"), m))

# monthly new-position cap holds across daily rebalances
from data import load_universe  # noqa: E402
from strategy import compute_features, decide, load_params, new_state  # noqa: E402

params = load_params("standard")
uni = load_universe()
sectors = uni.set_index("ticker")["sector"]
feat = compute_features(close, volume, params)
i = len(close) - 1
full = new_state(100_000)
orders, _ = decide(full, feat, i, sectors, params, m, rebalance=True)
expect(f"first build opens {len(orders)} names (refill to minimum is exempt)", len(orders) >= 15)
in_sector = pd.Series({o["ticker"]: o["weight"] for o in orders}).groupby(sectors).sum()
expect(f"first build stays within 25% for a sector (the largest has {in_sector.max():.1%})", in_sector.max() <= 0.25 + 1e-9)
capped = new_state(100_000)
capped["new_positions"] = {str(close.index[i].to_period("M")): 5}
for o in orders[:15]:
    capped["positions"][o["ticker"]] = {"shares": 1.0, "avg_cost": 1.0, "entry_date": close.index[i],
                                        "high": 1.0, "last_price": 1.0, "last_rank": o["rank"]}
more, _ = decide(capped, feat, i, sectors, params, copy.deepcopy(m), rebalance=True)
expect("no new names once 5 were opened this month", not [o for o in more if o["action"] == "buy"])

# dated exclusions: ROKU is excluded only from 2026-06-12, and a held excluded stock is sold at once
from strategy import excluded_tickers, rank  # noqa: E402

expect("ROKU not excluded before the deal news", "ROKU" not in excluded_tickers(m, "2026-06-11"))
expect("ROKU excluded from 2026-06-12", "ROKU" in excluded_tickers(m, "2026-06-12"))
held = new_state(100_000)
held["positions"]["ROKU"] = {"shares": 10.0, "avg_cost": float(close["ROKU"].iloc[i]), "entry_date": close.index[i],
                             "high": float(close["ROKU"].iloc[i]), "last_price": float(close["ROKU"].iloc[i]), "last_rank": 45}
ro, _ = decide(held, feat, i, sectors, params, copy.deepcopy(m), rebalance=False)
expect("held ROKU is sold at the next run despite the 20-day minimum hold",
       any(o["ticker"] == "ROKU" and o["action"] == "sell" and o["reason"].startswith("excluded") for o in ro))
build, _ = decide(new_state(100_000), feat, i, sectors, params, copy.deepcopy(m), rebalance=True)
expect("ROKU is never bought while excluded, although its rank is good enough",
       rank(feat, i, sectors, params, m).at["ROKU", "rank"] <= len(build) and all(o["ticker"] != "ROKU" for o in build))

# risk modes: Risk x2 doubles the limits and still passes the mandate's consistency checks
from mandate import load_mandate as LM, validate  # noqa: E402
from strategy import load_params as LP  # noqa: E402

m2, p2 = LM("riskx2"), LP("riskx2")
expect("Risk x2 doubles the drawdown limit and stops",
       m2["risk"]["max_drawdown_hard"] == 2 * LM("standard")["risk"]["max_drawdown_hard"]
       and m2["risk"]["position_stop_loss"] == 2 * LM("standard")["risk"]["position_stop_loss"])
expect("Risk x2 targets 9 names of up to 16%", p2["selection"]["target_positions"] == 9
       and m2["portfolio"]["position_size"]["max_weight"] == 0.16)
expect("Risk x2 mandate is internally consistent", not validate(m2)[0])
big = [{"ticker": "AAPL", "action": "buy", "weight": 0.16}]
try:
    T.pre_trade_checks(big, new_state(100_000), 100_000, LM("standard"))
    expect("standard mode rejects a 16% order", False)
except SystemExit:
    expect("standard mode rejects a 16% order", True)
expect("Risk x2 accepts a 16% order (no margin)", T.pre_trade_checks(big, new_state(100_000), 100_000, m2) <= 1.0)
mf, pf = LM("focused"), LP("focused")
expect("Focused keeps Standard's risk budget and takes Risk x2's concentration",
       mf["risk"] == LM("standard")["risk"] and pf["regime"] == LP("standard")["regime"]
       and pf["selection"] == p2["selection"] and mf["portfolio"]["sector"] == m2["portfolio"]["sector"])
expect("Focused mandate is internally consistent", not validate(mf)[0])
# tranches: 4 slices on trading days 1/6/11/16, account-level wash-sale history, live trader refuses them
from strategy import book_step, month_day, new_book, schedule  # noqa: E402,F811

mt4, pt4 = LM("focused_t4"), LP("focused_t4")
expect("Focused T4 inherits Focused and rebalances on days 1, 6, 11, 16",
       schedule(mt4) == [1, 6, 11, 16] and pt4["selection"] == pf["selection"] and schedule(mf) == [1])
mday = month_day(close.index)
expect("month_day numbers trading days within each month",
       all(mday[k] == 1 for k in range(1, len(close)) if close.index[k].month != close.index[k - 1].month))
book = new_book(100_000, mt4)
expect("a 4-tranche book splits the capital equally", len(book) == 4 and all(b["cash"] == 25_000 for b in book))
first_day = next(k for k in range(len(close) - 60, len(close)) if mday[k] == 1)
pend, built = [[] for _ in book], {}
for k in range(first_day, min(first_day + 16, len(close))):
    pend, ctx = book_step(book, pend, feat, k, sectors, pt4, copy.deepcopy(mt4), schedule(mt4), mday)
    for j, o in enumerate(pend):
        if any(x["action"] == "buy" for x in o):
            built.setdefault(j, mday[k])
expect(f"each tranche first buys on its own day {built}", all(built.get(j) == d for j, d in enumerate([1, 6, 11, 16]) if j in built)
       and 0 in built)
book[0]["loss_sales"]["XYZ"] = close.index[first_day]
book_step(book, [[] for _ in book], feat, first_day + 1, sectors, pt4, copy.deepcopy(mt4), schedule(mt4), mday)
expect("a loss sale in one tranche blocks rebuys in every tranche", all("XYZ" in b["loss_sales"] for b in book))
import json  # noqa: E402

import tranche_ledger as L  # noqa: E402


def ledger_matches_broker():
    raw = L.load(T.STATE_PATH)
    shares = {}
    for st in raw["tranches"]:
        for t, q in st["positions"].items():
            shares[t] = shares.get(t, 0.0) + q["shares"]
    pos_ok = all(abs(shares.get(B.from_alpaca(sym), 0.0) - p["qty"]) < 1e-6 for sym, p in fake.pos.items()) and \
        all(B.to_alpaca(t) in fake.pos for t in shares)
    cash_ok = abs(sum(st["cash"] for st in raw["tranches"]) - fake.cash) < 0.01
    return raw, pos_ok, cash_ok


orig_lm, orig_lp = T.load_mandate, T.load_params
today_n = int(month_day(close.index)[-1])


def t4_mandate(days):
    m = LM("focused_t4")
    m["horizon"]["tranche_days"] = days
    return m


# tranche 1's day is today; the others come later in the month
T.load_mandate, T.load_params = (lambda *a, **k: t4_mandate([today_n, today_n + 1, today_n + 2, today_n + 3])), \
    (lambda *a, **k: LP("focused_t4"))
try:
    fake.submitted = []
    T.main(args(force=True), broker=brk)
    raw, pos_ok, cash_ok = ledger_matches_broker()
    rep = sorted(p for p in T.REPORT_DIR.glob("*.md") if "dry-run" not in p.name)[-1].read_text()
    expect("switching to a tranched mode splits the account into 4 tranches",
           raw.get("format") == "tranches" and len(raw["tranches"]) == 4 and "split the one-portfolio account" in rep)
    expect("after the split, ledger shares and cash match the broker", pos_ok and cash_ok)
    expect("staggered switch: tranche 1 switched today, tranches 2-4 keep their inherited holdings",
           "transition" not in raw["tranches"][0] and all(raw["tranches"][j].get("transition") for j in (1, 2, 3))
           and "Tranche 1 switched" in rep)
    n0 = len(raw["tranches"][0]["positions"])
    sent = [r for r in fake.submitted if not isinstance(r, tuple)]
    syms = [r.symbol for r in sent]
    expect(f"net orders: at most one broker order per stock and side ({len(sent)} sent)",
           len(syms) == len({(r.symbol, str(r.side)) for r in sent}))
    expect("the switch also buys a stock that the account doesn't hold yet", set(syms) - set(fake.pos))
    fake.fill_all(close.iloc[-1].to_dict())
    T.main(args(force=True), broker=brk)
    raw, pos_ok, cash_ok = ledger_matches_broker()
    expect("fills are allocated back to the tranches: ledger matches the broker", pos_ok and cash_ok)
    w0 = [q["shares"] * q["last_price"] for q in raw["tranches"][0]["positions"].values()]
    eq0 = sum(w0) + raw["tranches"][0]["cash"]
    expect(f"tranche 1 now holds the Focused portfolio ({len(w0)} names, largest {max(w0) / eq0:.1%}, invested {sum(w0) / eq0:.0%})",
           8 <= len(w0) <= 10 and max(w0) / eq0 <= 0.16 + 1e-6 and sum(w0) / eq0 > 0.8)
    expect("filled orders are consumed from the open-order records",
           all(rec["cid"] not in {c.client_order_id for c in fake.closed} for rec in raw.get("open_orders", [])))
finally:
    T.load_mandate, T.load_params = orig_lm, orig_lp
fake.fill_all(close.iloc[-1].to_dict())
T.main(args(force=True), broker=brk)
back = json.loads(T.STATE_PATH.read_text())
expect("returning to a one-portfolio mode merges the tranches back", back.get("format") != "tranches" and back["positions"])

# a fresh tranched account: every tranche buys (daily override is on), fills are split back, then a joint sale
saved_paths = (T.STATE_DIR, T.STATE_PATH, T.REPORT_DIR)
T.STATE_DIR = TMP / "broker_state_t4"
T.STATE_PATH, T.REPORT_DIR = T.STATE_DIR / "state.json", TMP / "reports_t4"
fake2 = FakeClient()
brk2 = B.PaperBroker(client=fake2, data_client=None)
fake, real_fake = fake2, fake      # ledger_matches_broker() reads `fake`
T.load_mandate, T.load_params = (lambda *a, **k: t4_mandate([today_n - 15, today_n - 10, today_n - 5, today_n])), \
    (lambda *a, **k: LP("focused_t4"))
try:
    T.main(args(), broker=brk2)
    buys = [r for r in fake2.submitted if not isinstance(r, tuple)]
    raw0 = L.load(T.STATE_PATH)
    expect(f"a fresh tranched account builds only the tranche due today ({len(buys)} buys, all for tranche 4)",
           buys and all({a["tranche"] for a in rec["allocations"]} == {3} for rec in raw0["open_orders"])
           and all(raw0["tranches"][j]["last_rebalance"] is not None for j in (0, 1, 2)))
    fake2.fill_all(close.iloc[-1].to_dict())
    T.main(args(force=True), broker=brk2)
    raw, pos_ok, cash_ok = ledger_matches_broker()
    expect("buy fills land in tranche 4: ledger matches the broker", pos_ok and cash_ok
           and raw["tranches"][3]["positions"] and not raw["tranches"][0]["positions"])
    # give two tranches a stake in an excluded stock: both must sell it through one broker order
    px = float(close["ROKU"].iloc[-1])
    fake2.pos["ROKU"] = {"qty": 30.0, "avg": px, "px": px}
    raw = L.load(T.STATE_PATH)
    for j, q in ((0, 20.0), (1, 10.0)):
        raw["tranches"][j]["positions"]["ROKU"] = {"shares": q, "avg_cost": px, "entry_date": close.index[-1],
                                                   "high": px, "last_price": px, "last_rank": 40}
        raw["tranches"][j]["cash"] -= q * px
    fake2.cash -= 30 * px
    L.save(raw, T.STATE_PATH)
    fake2.submitted = []
    T.main(args(force=True), broker=brk2)
    sells = [r for r in fake2.submitted if not isinstance(r, tuple) and r.symbol == "ROKU"]
    rec = next((r for r in L.load(T.STATE_PATH)["open_orders"] if r["ticker"] == "ROKU"), None)
    expect("two tranches' sales of ROKU go out as one broker order for the full 30 shares",
           len(sells) == 1 and abs(float(sells[0].qty) - 30.0) < 1e-6 and rec and len(rec["allocations"]) == 2)
    fake2.fill_all(close.iloc[-1].to_dict())
    T.main(args(force=True), broker=brk2)
    raw, pos_ok, cash_ok = ledger_matches_broker()
    expect("after the sale fills, ROKU is gone from every tranche and the ledger matches the broker",
           pos_ok and cash_ok and all("ROKU" not in st["positions"] for st in raw["tranches"])
           and raw["tranches"][0]["realized"]["short_term"] < 0)
finally:
    T.load_mandate, T.load_params = orig_lm, orig_lp
    T.STATE_DIR, T.STATE_PATH, T.REPORT_DIR = saved_paths
    fake = real_fake
x2_orders, _ = decide(new_state(100_000), feat, i, sectors, p2, copy.deepcopy(m2), rebalance=True)
x2_buys = [o for o in x2_orders if o["action"] == "buy"]
expect(f"Risk x2 first build opens {len(x2_buys)} names at <= 16% each",
       8 <= len(x2_buys) <= 10 and all(o["weight"] <= 0.16 + 1e-9 for o in x2_buys))

ks = T.ROOT / "KILL_SWITCH"
ks.touch()
try:
    T.main(args(force=True), broker=brk)
    expect("kill switch stops trading", False)
except SystemExit as e:
    expect("kill switch stops trading", "KILL_SWITCH" in str(e))
finally:
    ks.unlink()
expect("real project KILL_SWITCH untouched by tests", ks.parent != REAL_ROOT)

print(f"\n{'ALL PASSED' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
