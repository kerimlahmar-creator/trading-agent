"""Offline unit tests for what Yahoo loses (data.py's download, and the trader's monthly review without a price or without a
company's data), for what the next try makes up for and what it must not buy back, and for the order in which account B
buys stocks with equal scores.

No network, no keys, no orders; made-up prices, a made-up signal and a pretend broker for account B.
Run from the project folder:  .venv/bin/python tests/test_missing_prices.py
"""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import data as D  # noqa: E402
import paper as P  # noqa: E402
import trade_alpaca as T  # noqa: E402
import trade_alpaca_b as B  # noqa: E402  (puts account B's own pieces into T)

tmp = tempfile.TemporaryDirectory()
TMP = Path(tmp.name)
D.DATA_DIR = TMP
fails = 0


def expect(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name)


# 40 stocks that all rise a little, over 400 trading days until yesterday
DAYS = pd.bdate_range(end=pd.Timestamp.today().normalize() - pd.Timedelta(days=1), periods=400)
STOCKS = [f"S{n:02d}" for n in range(40)]
noise = np.random.default_rng(1).normal(0.0008, 0.01, (len(DAYS), len(STOCKS) + 2))
CLOSE = pd.DataFrame(50 * np.exp(noise.cumsum(axis=0)), index=DAYS, columns=STOCKS + D.BENCHMARKS)
VOLUME = CLOSE * 0 + 5e6


def yahoo(*answers):
    """A pretend yf.download that gives `answers` one after the other, and a list of what it was asked."""
    asked, answers = [], list(answers)

    def download(tickers, **how):
        asked.append((list(tickers), how["threads"], how["start"]))
        close = answers.pop(0)
        return pd.concat({"Close": close.reindex(columns=tickers), "Volume": VOLUME.reindex(columns=tickers)}, axis=1)
    return download, asked


def prices(*answers, path=TMP / "prices.pkl"):
    """load_prices() with a pretend Yahoo: (close or the error, what was asked, pauses)."""
    download, asked = yahoo(*answers)
    with mock.patch.object(D.yf, "download", download), mock.patch.object(D.time, "sleep") as sleep:
        try:
            result = D.load_prices(STOCKS, path=path, refresh=True)[0]
        except RuntimeError as e:
            result = str(e)
    return result, asked, [c.args[0] for c in sleep.call_args_list]


# ---------------------------------------------------------------- the download
ALL = sorted(CLOSE)
close, asked, pauses = prices(CLOSE)
START = "2013-06-01"
expect("every price there: one request, no pause", asked == [(ALL, True, START)] and not pauses and close.equals(CLOSE[ALL]))
close, asked, pauses = prices(CLOSE.assign(S03=np.nan, S07=0.0), CLOSE)
expect("two lost: only they are asked for again, after a pause, one at a time",
       asked == [(ALL, True, START), (["S03", "S07"], False, START)] and pauses == [D.PAUSE] and D.PAUSE >= 60)
expect("two lost: the second answer completes the prices, in the usual order", close.equals(CLOSE[ALL]))
saved = (TMP / "prices.pkl").read_bytes()
error, *_ = prices(CLOSE.iloc[:0], CLOSE.iloc[:0])
expect("no prices at all: an error, and the saved prices stay",
       "no prices at all" in error and (TMP / "prices.pkl").read_bytes() == saved)

for case, there, days, again in (("every price there: they are used again", CLOSE, 0, False),
                                 ("a price for the last day is missing: all are asked for again", CLOSE.copy(), 0, True),
                                 ("a backtest doesn't need the last day: they are used again", CLOSE.copy(), 4, False)):
    if there is not CLOSE:
        there.loc[DAYS[-1], "S03"] = np.nan
    pd.to_pickle((there[ALL], VOLUME[ALL]), TMP / "prices.pkl")
    download, asked = yahoo(CLOSE)
    with mock.patch.object(D.yf, "download", download), mock.patch.object(D, "_last_complete_session", lambda: DAYS[-1]):
        close = D.load_prices(STOCKS, path=TMP / "prices.pkl", max_age_days=days)[0]
    expect(f"saved prices, {case}", bool(asked) == again and (close.equals(CLOSE[ALL]) or days == 4))

page = pd.DataFrame({"ticker": [f"T{n}" for n in range(900)] + ["TXCP[35]", "BRK.B "], "name": "", "sector": ""})
with mock.patch.object(D, "_read_constituents", lambda url: page.copy()), \
        mock.patch.object(D, "UNIVERSE_PATH", TMP / "universe.csv"), mock.patch.object(D, "SNAPSHOT_DIR", TMP / "lists"):
    D.load_universe(refresh=True)
expect("a footnote on Wikipedia is not part of the ticker",
       pd.read_csv(TMP / "universe.csv")["ticker"].tolist()[-2:] == ["TXCP", "BRK-B"])


# ---------------------------------------------------------------- the trader
HELD = {"S05": 60.0, "S06": 1000.0}      # what account B holds, and what it paid for a share. S06 is far below its stop.
PRICE = {**CLOSE.iloc[-1], "OLD": 100.0}     # the broker's


class Killed(BaseException):
    """macOS or daily.py ends the trader before it can save its records."""


class Broker:
    """Starts with $10,000 of each stock in `held`. Fills orders at once, but refuses those for the stocks in `refuse`. `lose` is
    {stock: error}: its first order is filled, too, but the trader gets the error instead of an answer."""
    def __init__(self, held, cash, refuse=(), lose={}):
        self.cost, self.qty = {**PRICE, **held}, {t: 10_000 / PRICE[t] for t in held}
        self.cash, self.refuse, self.lose, self.sent, self.filled = cash, {*refuse}, {**lose}, [], []

    def account(self):
        return {"account": "...TEST", "equity": self.cash + sum(q * PRICE[t] for t, q in self.qty.items()), "cash": self.cash}

    def positions(self):
        return {t: {"qty": q, "avg_entry_price": self.cost[t], "current_price": PRICE[t], "market_value": q * PRICE[t]}
                for t, q in self.qty.items()}

    def clock(self):
        return {"is_open": True, "next_open": pd.Timestamp.now(tz=T.ET) + pd.Timedelta(days=1)}

    def last_session(self):
        return self.day

    open_orders = lambda self: []  # noqa: E731
    closed_orders = lambda self, after: self.filled  # noqa: E731
    tradable = lambda self, t: True  # noqa: E731

    def order(self, action, t, qty, cid=None):
        if t in self.refuse:
            raise RuntimeError("the broker refuses")
        self.sent.append((action, t))
        self.qty[t] = self.qty.get(t, 0.0) + qty
        self.cash -= qty * PRICE[t]
        if self.qty[t] < 1e-5:
            del self.qty[t]
        self.filled.append({"symbol": t, "side": "buy" if qty > 0 else "sell", "status": "filled", "filled_qty": abs(qty),
                            "filled_avg_price": PRICE[t], "filled_at": pd.Timestamp.now(tz=T.ET), "client_order_id": cid})
        if t in self.lose:
            raise self.lose.pop(t)
        return NS(status="accepted")

    def close(self, t):
        return self.order("sell", t, -self.qty[t])

    def buy_notional(self, t, notional, cid):
        return self.order("buy", t, notional / PRICE[t], cid)

    def sell_qty(self, t, qty, cid):
        return self.order("trim", t, -qty, cid)


T.STATE_DIR, T.STATE_PATH, T.REPORT_DIR = TMP, TMP / "state.json", TMP / "reports"
T.ROOT = B.ROOT = TMP
T.RECENT_PRICES = TMP / "recent.pkl"
B.SIGNAL, B.SIGNAL_META = TMP / "signal.csv", TMP / "signal_meta.json"
T.quality_screen = lambda *a: lambda t: (True, "")
LAST_MONTH, TODAY = DAYS[-1] - pd.DateOffset(months=1), pd.Timestamp.today()
# The first 30 stocks have a score, S00 the best one. OLD has one too, but is no longer on the list.
pd.DataFrame({"score": [5 - n / 10 for n in range(31)], "insider": 0.0, "innovation": 0.0, "founder": 1.0},
             index=pd.Index([*STOCKS[:30], "OLD"], name="ticker")).to_csv(B.SIGNAL)


def start(broker, close=CLOSE, today=STOCKS, signal_age=0):
    """One start of account B's trader, for the last day in `close`, which has all that Yahoo knows now. `today` is the stock
    list if it is downloaded again (or the error). Gives back the broker, the orders that went through, the new state, the
    report, what was printed, the pauses, and downloads of the list."""
    downloads, before = [], len(broker.sent)

    def yahoo_now(tickers, **how):
        there = close.reindex(columns=tickers)
        return pd.concat({"Close": there, "Volume": VOLUME.reindex(columns=tickers).where(there.notna())}, axis=1)

    def stock_list(refresh=False, **kw):
        downloads.extend([1] * refresh)
        if refresh and isinstance(today, Exception):
            raise today
        tickers = today if refresh else STOCKS
        return pd.DataFrame({"ticker": tickers, "sector": [f"sector {int(t[1:]) % 8}" for t in tickers]})
    broker.day = close.index[-1]
    B.SIGNAL_META.write_text(json.dumps({"as_of": str((TODAY - pd.Timedelta(days=signal_age)).date())}))
    with mock.patch.object(D.yf, "download", yahoo_now), mock.patch.object(D, "_last_complete_session", lambda: broker.day), \
            mock.patch.object(T, "load_universe", stock_list), mock.patch("paper.earnings_soon", lambda *a: None), \
            mock.patch.object(B, "broker_b", lambda: broker), mock.patch("time.sleep") as sleep, \
            contextlib.redirect_stdout(io.StringIO()) as printed, contextlib.suppress(Killed):
        B.main([])
    state = T.ledger.load(T.STATE_PATH)
    return NS(broker=broker, sent=broker.sent[before:], printed=printed.getvalue(), downloads=len(downloads),
              state=state if state.get("format") == "tranches" else T.load_state(0, T.STATE_PATH),
              pauses=[c.args[0] for c in sleep.call_args_list],
              report=(TMP / "reports" / f"{broker.day.date()}.md").read_text())


def trade(close, today=STOCKS, reviewed=LAST_MONTH, signal_age=0, held=HELD, bought=LAST_MONTH, cash=80_000.0, refuse=(),
          lose={}, high={}, **saved):
    """The first start for a day. `reviewed` is the day of the last monthly trades, `high` the highest price since a stock was
    bought, `saved` the rest of the trader's records."""
    state = {**T.new_state(100_000.0), "last_run": LAST_MONTH, "last_rebalance": reviewed, "pending": [], **saved}
    state["positions"] = {t: {"shares": 1.0, "avg_cost": cost, "entry_date": bought, "high": high.get(t, 1.0),
                              "last_price": PRICE[t], "last_rank": 1} for t, cost in held.items()}
    T.save_state(state, T.STATE_PATH)
    T.RECENT_PRICES.unlink(missing_ok=True)
    return start(Broker(held, cash, refuse, lose), close, today, signal_age)


def lost(*stocks, days=slice(None), close=CLOSE):
    """The prices without those of these stocks: all of them, or only some days."""
    close = close.copy()
    close.loc[close.index[days], list(stocks)] = np.nan
    return close.dropna(axis=1, how="all")


STOP = ("sell", "S06")      # S06 is far below its stop
full = trade(CLOSE)
expect("every price there: the monthly trades go ahead", ("buy", "S00") in full.sent and STOP in full.sent
       and full.state["last_rebalance"] == DAYS[-1] and not full.downloads and "trades wait" not in full.report + full.printed)
r = trade(lost("S35"))
expect("no price for a stock without a score: the same trades", r.sent == full.sent and not r.downloads)
r = trade(lost("S09"), today=[t for t in STOCKS if t not in ("S00", "S09")])
expect("a stock without a price has left the index: the trades go ahead, with the new list", ("buy", "S01") in r.sent
       and not {("buy", "S00"), ("buy", "S09")} & set(r.sent) and r.state["last_rebalance"] == DAYS[-1])
r = trade(lost("S05"), today=[t for t in STOCKS if t != "S05"])
expect("a held stock without a price has left the index: sold, at the broker's price", {("sell", "S05"), STOP} <= set(r.sent)
       and ("buy", "S00") in r.sent
       and np.isclose(sum(r.state["realized"].values()), sum(10_000 * (1 - cost / PRICE[t]) for t, cost in HELD.items())))

r = trade(CLOSE, held={**HELD, "OLD": 100.0}, bought=DAYS[-5])
expect("a stock without any prices that is too new to be sold: the trades go ahead without it", ("buy", "S00") in r.sent
       and STOP in r.sent and "OLD" in r.state["positions"])

last_day = slice(-1, None)
for case, run, why in (
        ("a stock with a score has no price", trade(lost("S09")), "no price for S09"),
        ("a stock with a score has no price for the last day", trade(lost("S09", days=last_day)), "no price for S09"),
        ("one of two stocks without a price has left the index", trade(lost("S09", "S10"), today=[
            t for t in STOCKS if t != "S09"]), "no price for S10"),
        ("a held stock has no price", trade(lost("S05")), "no price for S05"),
        ("the stock with the stop-loss has no price", trade(lost("S06")), "no price for S06"),
        ("the stock with the stop-loss has no price for the last day", trade(lost("S06", days=last_day)), "no price for S06"),
        ("SPY has no price", trade(lost("SPY")), "no price for SPY"),
        ("SPY has no price for the last day", trade(lost("SPY", days=last_day)), "no price for SPY"),
        ("the list can't be downloaded", trade(lost("S09"), today=ConnectionError("no answer from Wikipedia")),
         "no price for S09, and the stock list could not be downloaded again (ConnectionError: no answer from Wikipedia)"),
        ("the signal is too old", trade(CLOSE, signal_age=B.MAX_SIGNAL_AGE_DAYS + 1), "the signal is 5 days old")):
    expect(f"{case}: the monthly trades wait, and the stop-loss still sells", run.sent == [STOP]
           and run.state["last_rebalance"] == LAST_MONTH and np.isfinite(sum(run.state["realized"].values())))
    expect(f"{case}: the report and the log say why", f"trades wait:** {why}" in run.report and f"trades wait: {why}" in run.printed)
expect("a signal at the age limit is fine", trade(CLOSE, signal_age=B.MAX_SIGNAL_AGE_DAYS).sent == full.sent)

for case, close in (("every price there", CLOSE), ("a stock lost", lost("S09")), ("SPY lost", lost("SPY")),
                    ("the stock with the stop-loss lost", lost("S06"))):
    r = trade(close, reviewed=DAYS[-1], signal_age=30)
    expect(f"an ordinary day, {case}: only the stop-loss", r.sent == [STOP] and not r.downloads and "trades wait" not in r.report)

# After a loss of 60%, account B buys nothing for at least 30 days, and until SPY is above its 200-day average.
HALT = {"reviewed": DAYS[-1], "halted": True, "halted_since": DAYS[-60], "hwm": 1_000_000.0}
r = trade(CLOSE, **HALT)
expect("SPY is above its average: the halt ends", not r.state["halted"] and "No price for SPY" not in r.report)
for case, close in (("SPY lost", lost("SPY")), ("SPY lost on the last day", lost("SPY", days=last_day))):
    r = trade(close, **HALT)
    expect(f"{case}: the halt goes on, and the report says why", r.state["halted"] and r.state["hwm"] == 1_000_000
           and "No price for SPY" in r.report)

# After a big loss, account B may only be half invested, so it sells some of the stock with the worst rank.
CUT = {"reviewed": DAYS[-1], "held": {"S00": 60.0, "S20": 60.0}, "cash": 5_000.0, "hwm": 1_000_000.0}
for case, close in (("every price there", CLOSE), ("the best stock lost", lost("S00")),
                    ("the best stock lost on the last day", lost("S00", days=last_day))):
    r = trade(close, **CUT)
    expect(f"a forced cut, {case}: it hits the worst stock", r.sent == [("trim", "S20")])
r = trade(CLOSE, **{**CUT, "held": {"S00": 60.0, "S35": 60.0}})
expect("a forced cut: a stock without a score is the worst one", r.sent == [("trim", "S35")])

# ---------------------------------------------------------------- days without a price in the past
# S00 is the best stock, and S05 is held.
for case, days in (("one day", [-100]), ("the day that the one-month change starts from", [-22]), ("the day before the last", [-2]),
                   ("22 days in a row", slice(-60, -38)), ("15 of the last 30 days", slice(-20, -5))):
    r, gap = trade(lost("S00", "S05", days=days)), [str(d.date()) for d in DAYS[days]]
    said = gap[0] if len(gap) == 1 else f"{len(gap)} days from {gap[0]} to {gap[-1]}"
    expect(f"no price in the past, {case}: the same trades, and the report names the days", r.sent == full.sent
           and f"count as unchanged: S00 ({said}), S05 ({said})" in r.report)
expect("no price in the past for a stock without a score: the report doesn't mention it",
       "count as unchanged" not in full.report + trade(lost("S35", days=[-100])).report)
falling = CLOSE.assign(SPY=np.linspace(200, 100, len(DAYS)))
below, r = trade(falling), trade(lost("SPY", days=[-100], close=falling))
expect("no price for SPY on a day in the past: it still counts as below its average, and less money is invested",
       "RISK-OFF" in below.report and "RISK-OFF" in r.report and r.broker.cash == below.broker.cash > full.broker.cash + 1000)

# ---------------------------------------------------------------- the next try
# daily.py starts the trader again after "trades wait" or "  ERROR ". Until about 1:15 PM on the next day, that is for the same
# trading day.
r = trade(lost("S09", days=last_day))
still = start(r.broker, lost("S09", days=last_day))
expect("the price is still missing at the next start: the monthly trades still wait",
       not still.sent and "trades wait: no price for S09" in still.printed and still.state["last_rebalance"] == LAST_MONTH)
later = start(r.broker)
expect("the price is there at the next start: the monthly trades go ahead, and the stop-loss isn't sold twice",
       ("buy", "S00") in later.sent and [STOP, *later.sent] == full.sent and later.state["last_rebalance"] == DAYS[-1])
expect("several tries for a day: the report has all of them", later.report.count("trades wait:** no price for S09") == 2
       and later.report.count(", next try: ") == 2 and "SELL S06" in later.report and "BUY S00" in later.report)
later = start(r.broker)
expect("the monthly trades are done: a later start does nothing", not later.sent and "Already ran" in later.printed)

ORDINARY = {"reviewed": DAYS[-1]}
SPACE = {"held": {t: 60.0 for t in ("S05", "S07", "S08", "S09")}, "cash": 60_000.0}      # 5 new stocks fit in, the most for a month
for case, refused, kw in (("a stop-loss", STOP, ORDINARY), ("a stop-loss on the day of the monthly trades", STOP, {}),
                          ("a monthly purchase", ("buy", "S00"), {}), ("the last of 5 purchases", ("buy", "S04"), SPACE),
                          ("the first of 5 purchases", ("buy", "S00"), SPACE),
                          ("a monthly sale", ("sell", "S35"), {"held": {**HELD, "S35": 60.0}})):
    usual = trade(CLOSE, **kw)
    r = trade(CLOSE, refuse=[refused[1]], **kw)
    expect(f"the broker refuses {case}: the other orders go out, and the report says so", refused in usual.sent
           and refused not in r.sent and set(r.sent) <= set(usual.sent) and f"go through:** {refused[1]}." in r.report)
    r.broker.refuse.clear()
    later = start(r.broker)
    expect(f"the broker refuses {case}: the next start sends it", refused in later.sent
           and {*r.sent, *later.sent} == {*usual.sent} and len(r.sent + later.sent) == len(usual.sent)
           and later.state["last_rebalance"] == DAYS[-1])
    expect(f"the broker refuses {case}: in the same size", {*r.broker.qty} == {*usual.broker.qty}
           and np.isclose(r.broker.qty.get(refused[1], 0), usual.broker.qty.get(refused[1], 0), rtol=0.01))
    expect(f"the broker refuses {case}: after that, nothing is left to do", "Already ran" in start(r.broker).printed)
r = trade(CLOSE, refuse=["S00"], **SPACE)
expect("a refused purchase doesn't count for the month's limit", r.state["new_positions"] == {str(DAYS[-1].to_period("M")): 4})
r = trade(CLOSE.iloc[:-1], refuse=["S00"], reviewed=DAYS[-2] - pd.DateOffset(months=1), **SPACE)
r.broker.refuse.clear()
later = start(r.broker)
expect("the next start is for the next trading day: it sends a refused purchase, too",
       ("buy", "S00") in later.sent and later.state["last_rebalance"] == DAYS[-1])

# Orders that are sent after the close are filled at the next open, before the next try for the same trading day.
r = trade(CLOSE.iloc[:-1], refuse=["S00"], reviewed=DAYS[-2] - pd.DateOffset(months=1))
for order in r.broker.filled:
    order["filled_at"] = DAYS[-1].tz_localize(T.ET) + pd.Timedelta(hours=9.5)
again, later = start(r.broker, CLOSE.iloc[:-1]), start(r.broker)
rows = [line for line in (again.report + later.report).splitlines() if line.startswith("| S06 ") and "| sell " in line]
expect("a sale is reported as filled only once, by the run that knows that day's close", len(rows) == 1 and "that day's close" in rows[0]
       and pd.read_csv(TMP / "fills.csv")["close"].notna().all())

# Seven good stocks, and two without a score that have to pay for the two best ones that aren't there yet.
SWAP = {"held": {t: PRICE[t] for t in [*STOCKS[1:8], "S30", "S31"]}, "cash": 5_000.0}
usual, r = trade(CLOSE, **SWAP), trade(CLOSE, refuse=["S30"], **SWAP)
expect("the broker refuses one of two sales: one purchase has enough money, and the other waits, instead of a small one",
       usual.sent == [("sell", "S30"), ("sell", "S31"), ("buy", "S00"), ("buy", "S08")]
       and r.sent == [("sell", "S31"), ("buy", "S00")] and "needs the money of a sale" in r.report)
r.broker.refuse.clear()
later = start(r.broker)
expect("the next start does the rest, in full", later.sent == [("sell", "S30"), ("buy", "S08")]
       and later.state["last_rebalance"] == DAYS[-1] and np.isclose(r.broker.qty["S08"], usual.broker.qty["S08"]))

# A stop sells S00, the best stock, before the monthly trades are done. They must not buy it back at the next start.
GAIN = {"held": {"S00": PRICE["S00"] / 2, "S35": 60.0}, "high": {"S00": PRICE["S00"] * 3}}
for stop, kw in (("a trailing stop sells at a gain", GAIN), ("a stop-loss sells", {"held": {"S00": 1000.0, "S35": 60.0}})):
    usual = trade(CLOSE, **kw)
    for case, close, trouble in (
            ("the monthly trades wait", lost("S09", days=last_day), {}),
            ("they wait and the answer to the sale gets lost", lost("S09", days=last_day), {"lose": {"S00": TimeoutError()}}),
            ("the broker refuses a purchase", CLOSE, {"refuse": ["S04"]}),
            ("the trader is killed after the sale", CLOSE, {"lose": {"S00": Killed()}})):
        r = trade(close, **kw, **trouble)
        r.broker.refuse.clear()
        later = start(r.broker)
        expect(f"{stop}, {case}: in the end, the same trades as without trouble", ("sell", "S00") in r.sent
               and sorted(r.sent + later.sent) == sorted(usual.sent) and later.state["last_rebalance"] == DAYS[-1])
        expect(f"{stop}, {case}: the same losses count for the 31 days without buying back",
               later.state["loss_sales"] == usual.state["loss_sales"])

usual, r = trade(CLOSE, reviewed=DAYS[-1]), trade(CLOSE, reviewed=DAYS[-1], lose={"S06": TimeoutError()})
expect("on an ordinary day, the answer to a stop-loss sale gets lost: the next start still counts the loss",
       start(r.broker).state["loss_sales"] == usual.state["loss_sales"] == {"S06": DAYS[-1]})
r = trade(CLOSE, refuse=["S01"])
r.broker.cash += r.broker.qty.pop("S00") * PRICE["S00"]
expect("a purchase that went through but was never filled is not a sale: the next start makes it again",
       ("buy", "S00") in r.sent and ("buy", "S00") in start(r.broker).sent)

# The next month's trades may buy such a stock again.
early, kw = CLOSE.iloc[:-30], {**GAIN, "bought": DAYS[-90], "last_run": DAYS[-90]}
r = trade(lost("S09", days=last_day, close=early), reviewed=early.index[-1] - pd.DateOffset(months=1), **kw)
done, later = start(r.broker, early), start(r.broker)
expect("sold while the monthly trades waited: those of the next month may buy it again", r.sent == [("sell", "S00")]
       and done.state["last_rebalance"] == early.index[-1] and ("buy", "S00") not in done.sent and ("buy", "S00") in later.sent)
r = trade(early, reviewed=early.index[-1], refuse=["S06"], **{**kw, "held": {**kw["held"], "S06": 1000.0}})
r.broker.refuse.clear()
later = start(r.broker)
expect("sold before the monthly trades became due: they may buy it again, also if another order was refused",
       r.sent == [("sell", "S00")] and {STOP, ("buy", "S00")} <= {*later.sent})

# ---------------------------------------------------------------- the company data for the quality screen
GOOD = {"marketCap": 5e10, "sector": "Energy", "operatingMargins": 0.2, "freeCashflow": 1e9, "debtToEquity": 50.0}


def screened(*answers, stock="S00", **kw):
    """Trades with the real quality screen. Yahoo gives `answers` for `stock`, one after the other, and good data for the
    others."""
    answers = list(answers)

    class Ticker:
        def __init__(self, t):
            self.t = t

        @property
        def info(self):
            answer = answers.pop(0) if self.t == stock else GOOD
            if isinstance(answer, Exception):
                raise answer
            return answer
    with mock.patch.object(T, "quality_screen", P.quality_screen), mock.patch.object(P.yf, "Ticker", Ticker):
        return trade(CLOSE, **kw)


BUSY = P.yf.exceptions.YFRateLimitError()
expect("company data, all there: the usual trades, no pause", (lambda r: r.sent == full.sent and not r.pauses)(screened(GOOD)))
for case, answer in (("an error", BUSY), ("no answer", {}), ("half an answer", {"marketCap": 5e10, "trailingPE": 20.0})):
    r = screened(answer, GOOD)
    expect(f"company data, {case}: asked again after a pause, then the usual trades", r.sent == full.sent and r.pauses == [D.PAUSE])
    r = screened(answer, answer)
    expect(f"company data, {case} twice: the monthly trades wait, and the stop-loss still sells", r.sent == [STOP]
           and "trades wait:** no company data for S00" in r.report and "trades wait: no company data for S00" in r.printed
           and "risk check" in r.printed and r.state["last_rebalance"] == LAST_MONTH and not r.state.get("new_positions"))
usual, month = trade(CLOSE, **SPACE), str(DAYS[-1].to_period("M"))
for so_far in ({}, {"new_positions": {month: 0}}):
    r = screened(BUSY, BUSY, stock="S04", **SPACE, **so_far)
    later = start(r.broker, CLOSE)
    expect("no company data for the last of 5 purchases: the next start still makes all 5", r.sent + later.sent == usual.sent
           and len(later.sent) == later.state["new_positions"][month] == 5)
r = screened({**GOOD, "operatingMargins": -0.1})
expect("a company that loses money: the next stock is bought instead", ("buy", "S00") not in r.sent and ("buy", "S01") in r.sent
       and not r.pauses and r.state["last_rebalance"] == DAYS[-1])
r = screened({k: v for k, v in GOOD.items() if k != "operatingMargins"})
expect("Yahoo knows the company but no margin: the next stock is bought instead", ("buy", "S00") not in r.sent and not r.pauses)

# ---------------------------------------------------------------- a mode with four tranches
FOUR = {**{t: 60.0 for t in STOCKS[:4]}, "S06": 1000.0}
parts = T.ledger.split({**T.new_state(50_000.0), "hwm": 100_000.0, "last_run": LAST_MONTH, "positions": {
    t: {"shares": 10_000 / PRICE[t], "avg_cost": cost, "entry_date": LAST_MONTH, "high": cost, "last_price": PRICE[t],
        "last_rank": 1} for t, cost in FOUR.items()}}, 4, [1] * 4, "riskx2_t4")      # each one is due from the first day of a month
for tranche in parts["tranches"]:
    tranche["last_rebalance"] = LAST_MONTH


def four(close=CLOSE, broker=None, screen=T.quality_screen, switch=False, refuse=()):
    """One start in that mode, the first one unless there is a `broker`. switch: it's the first month in that mode."""
    if not broker:
        T.ledger.save({**parts, "tranches": [{k: v for k, v in tranche.items() if switch or k != "transition"}
                                             for tranche in parts["tranches"]]}, T.STATE_PATH)
        T.RECENT_PRICES.unlink(missing_ok=True)
        broker = Broker(FOUR, 50_000.0, refuse)
    with mock.patch.object(B, "MODE", "riskx2_t4"), mock.patch.object(T, "schedule", lambda mandate: [1] * 4), \
            mock.patch.object(T, "quality_screen", screen):
        return start(broker, close)


def no_data(*a):
    def check(t):
        raise T.NotReady("no company data")
    return check


def made(r):
    return ("buy", "S04") in r.sent and all(
        tranche["last_rebalance"] == DAYS[-1] and "transition" not in tranche for tranche in r.state["tranches"])


STOP4 = ("trim", "S06")     # the four tranches' shares, in one order
for name, switch in (("four tranches", False), ("a switch to four tranches", True)):
    usual = four(switch=switch)
    expect(f"{name}, every price there: the monthly trades go ahead", made(usual) and "trades wait" not in usual.report
           and (STOP4 in usual.sent) != switch)      # S06 has a score, so it belongs to the new portfolio
    r = four(lost("S00", "SPY", days=[-100]), switch=switch)
    expect(f"{name}, no price in the past: the same trades, and the report names the day", r.sent == usual.sent
           and f"count as unchanged: S00 ({DAYS[-100].date()}), SPY (" in r.report)
    for case, close, screen, why in (("SPY lost", lost("SPY"), T.quality_screen, "no price for SPY"),
                                     ("SPY lost on the last day", lost("SPY", days=last_day), T.quality_screen, "no price for SPY"),
                                     ("the stock with the stop-loss lost", lost("S06"), T.quality_screen, "no price for S06"),
                                     ("no company data", CLOSE, no_data, "no company data")):
        r = four(close, screen=screen, switch=switch)
        expect(f"{name}, {case}: the monthly trades wait, and the stop-loss still sells", r.sent == [STOP4]
               and all(tranche["last_rebalance"] == LAST_MONTH and ("transition" in tranche) == switch
                       for tranche in r.state["tranches"]))
        expect(f"{name}, {case}: the report and the log say why", f"trades wait:** {why}" in r.report
               and f"trades wait: {why}" in r.printed)
        later = four(broker=r.broker)
        expect(f"{name}, {case}: the next start makes them", made(later) and STOP4 not in later.sent
               and (switch or {STOP4, *later.sent} == {*usual.sent}) and "Already ran" in four(broker=r.broker).printed)
    for refused in (usual.sent[0], ("buy", "S04"), usual.sent[-1]):
        r = four(switch=switch, refuse=[refused[1]])
        expect(f"{name}, the broker refuses to {' '.join(refused)}: the report says so, and the trades aren't done",
               refused in usual.sent and refused not in r.sent and f"go through:** {refused[1]}." in r.report
               and all(tranche["last_rebalance"] == LAST_MONTH for tranche in r.state["tranches"]))
        r.broker.refuse.clear()
        later = four(broker=r.broker)
        expect(f"{name}, the broker refuses to {' '.join(refused)}: the next start sends it", refused in later.sent
               and all(tranche["last_rebalance"] == DAYS[-1] for tranche in later.state["tranches"])
               and "Already ran" in four(broker=r.broker).printed)
T.STATE_PATH.unlink()

# signal.csv lists stocks with equal scores in the order that STRATEGY.md gives. tests/test_signals.py checks that.
order = [str(t) for t in np.random.default_rng(2).permutation(STOCKS[:30])]
pd.DataFrame({"score": 6.0, "insider": 0.0, "innovation": 0.0, "founder": 1.0}, index=pd.Index(order, name="ticker")).to_csv(B.SIGNAL)
bought = [t for side, t in trade(CLOSE).sent if side == "buy"]
expect("stocks with equal scores are bought in the signal's order", len(bought) > 4
       and bought == [t for t in order if t not in HELD][:len(bought)])

r = T.NotReady
with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(T, "load_universe", lambda **kw: pd.DataFrame({"ticker": STOCKS})):
    try:
        B._ready_to_rank(lost("S35"), pd.DataFrame({"ticker": STOCKS}))
    except T.NotReady as e:
        r = str(e)
expect("a strategy that ranks by price needs every stock's", r == "no price for S35")

print(f"\n{'ALL PASSED' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
