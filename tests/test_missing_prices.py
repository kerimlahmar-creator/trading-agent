"""Offline unit tests for prices that Yahoo loses (data.py's download, and the trader's monthly review without one), and for
the order in which account B buys stocks with equal scores.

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

page = pd.DataFrame({"ticker": [f"T{n}" for n in range(900)] + ["TXCP[35]", "BRK.B "], "name": "", "sector": ""})
with mock.patch.object(D, "_read_constituents", lambda url: page.copy()), \
        mock.patch.object(D, "UNIVERSE_PATH", TMP / "universe.csv"), mock.patch.object(D, "SNAPSHOT_DIR", TMP / "lists"):
    D.load_universe(refresh=True)
expect("a footnote on Wikipedia is not part of the ticker",
       pd.read_csv(TMP / "universe.csv")["ticker"].tolist()[-2:] == ["TXCP", "BRK-B"])


# ---------------------------------------------------------------- the trader
HELD = {"S05": 60.0, "S06": 1000.0}      # what account B holds, and what it paid for a share. S06 is far below its stop.


class Broker:
    """Holds 100 shares of each stock in `held`, at $100."""
    def __init__(self, held, cash):
        self.held, self.cash, self.sent = held, cash, []

    def account(self):
        return {"account": "...TEST", "equity": self.cash + 10_000.0 * len(self.held), "cash": self.cash}

    def positions(self):
        return {t: {"qty": 100.0, "avg_entry_price": cost, "current_price": 100.0, "market_value": 10_000.0}
                for t, cost in self.held.items()}

    def clock(self):
        return {"is_open": True, "next_open": pd.Timestamp.now(tz=T.ET) + pd.Timedelta(days=1)}

    def last_session(self):
        return DAYS[-1]

    open_orders = closed_orders = lambda self, **kw: []
    tradable = lambda self, t: True  # noqa: E731

    def close(self, t):
        self.sent.append(("sell", t))
        return NS(status="accepted")

    def buy_notional(self, t, notional, cid):
        self.sent.append(("buy", t))
        return NS(status="accepted")

    def sell_qty(self, t, qty, cid):
        self.sent.append(("trim", t))
        return NS(status="accepted")


T.STATE_DIR, T.STATE_PATH, T.REPORT_DIR = TMP, TMP / "state.json", TMP / "reports"
T.ROOT = B.ROOT = TMP
B.SIGNAL, B.SIGNAL_META = TMP / "signal.csv", TMP / "signal_meta.json"
T.quality_screen = lambda *a: lambda t: (True, "")
LAST_MONTH, TODAY = DAYS[-1] - pd.DateOffset(months=1), pd.Timestamp.today()
# The first 30 stocks have a score, S00 the best one. OLD has one too, but is no longer on the list.
pd.DataFrame({"score": [5 - n / 10 for n in range(31)], "insider": 0.0, "innovation": 0.0, "founder": 1.0},
             index=pd.Index([*STOCKS[:30], "OLD"], name="ticker")).to_csv(B.SIGNAL)


def trade(close, today=STOCKS, reviewed=LAST_MONTH, signal_age=0, held=HELD, bought=LAST_MONTH, cash=80_000.0, **saved):
    """One run of account B. `today` is the stock list if it is downloaded again (or the error), `reviewed` the day of the
    last monthly trades, `saved` the rest of the trader's records. Gives back the orders, the new state, the report, what
    was printed, and downloads of the list."""
    downloads = []

    def stock_list(refresh=False, **kw):
        downloads.extend([1] * refresh)
        if refresh and isinstance(today, Exception):
            raise today
        tickers = today if refresh else STOCKS
        return pd.DataFrame({"ticker": tickers, "sector": [f"sector {int(t[1:]) % 8}" for t in tickers]})
    state = {**T.new_state(100_000.0), "last_run": LAST_MONTH, "last_rebalance": reviewed, "pending": [], **saved}
    state["positions"] = {t: {"shares": 100.0, "avg_cost": 100.0, "entry_date": bought, "high": 100.0,
                              "last_price": 100.0, "last_rank": 1} for t in held}
    T.save_state(state, T.STATE_PATH)
    B.SIGNAL_META.write_text(json.dumps({"as_of": str((TODAY - pd.Timedelta(days=signal_age)).date())}))
    broker = Broker(held, cash)
    with mock.patch.object(T, "load_prices", lambda *a, **kw: (close.copy(), VOLUME.reindex(columns=close.columns))), \
            mock.patch.object(T, "load_universe", stock_list), mock.patch("paper.earnings_soon", lambda *a: None), \
            mock.patch.object(B, "broker_b", lambda: broker), contextlib.redirect_stdout(io.StringIO()) as printed:
        B.main([])
    return NS(sent=broker.sent, state=T.load_state(0, T.STATE_PATH), printed=printed.getvalue(), downloads=len(downloads),
              report=next((TMP / "reports").glob("*.md")).read_text())


def lost(*stocks, days=slice(None)):
    """The prices without those of these stocks: all of them, or only some days."""
    close = CLOSE.copy()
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
       and np.isclose(sum(r.state["realized"].values()), 100 * (100 - 60) + 100 * (CLOSE["S06"].iloc[-1] - 1000)))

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
           and run.state["last_rebalance"] == LAST_MONTH and run.state["last_run"] == DAYS[-1]
           and np.isfinite(sum(run.state["realized"].values())))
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
