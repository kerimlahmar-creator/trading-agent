"""Offline unit tests for insider_founder/signals.py (no network; made-up stocks, prices and filings).

Run from the project folder:  .venv/bin/python tests/test_signals.py
"""
import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
import yfinance as yf

# signals.py keeps its data next to itself, so the tests use a copy of it in a temp folder: they can never touch the real
# signal, which the trader reads.
PROJECT = Path(__file__).resolve().parents[1]
tmp = tempfile.TemporaryDirectory()
ROOT = Path(tmp.name)
DATA = ROOT / "insider_founder" / "data"
for folder in (DATA, ROOT / "data", ROOT / "research" / "data"):
    folder.mkdir(parents=True)
for name in ("signals.py", "sec_form4.py"):
    shutil.copy(PROJECT / "insider_founder" / name, ROOT / "insider_founder")
shutil.copy(PROJECT / "data.py", ROOT)
sys.path[:0] = [str(ROOT / "insider_founder"), str(ROOT)]
import data as D  # noqa: E402
import signals as S  # noqa: E402

assert D.UNIVERSE_PATH == ROOT / "data" / "universe.csv", "the tests must not touch the real stock list"

fails = 0


def expect(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name)


# ---------------------------------------------------------------- made-up data
# Every company has 100 shares at $10. BBB spends the most on R&D for its size, AAA and NEW a little. CCC and NEW are led
# by their founders, an insider bought DDA/DDB (two share classes of one company), and EEE has nothing the signal looks at.
# FFF spends on R&D, but the SEC has no number of shares for it.
CIKS = {"AAA": 1, "BBB": 2, "CCC": 3, "DDA": 4, "DDB": 4, "EEE": 5, "NEW": 6, "FFF": 7}
STOCKS = ["AAA", "BBB", "CCC", "DDA", "DDB", "EEE", "FFF"]
NEEDED = ["AAA", "BBB", "DDA"]      # R&D and a number of shares: only these need a price
SCORES = {"DDA": 3.0, "DDB": 3.0, "BBB": 1.5, "CCC": 1.0}
CLOSES = pd.DataFrame(10.0, index=pd.bdate_range("2026-12-16", periods=3), columns=[*STOCKS, "NEW"]).assign(DDB=9.0)
CLOSES = CLOSES.mul([0.8, 1.5, 1.0], axis=0)        # only the last day has the right price


def stock_list(tickers):
    pd.DataFrame({"ticker": tickers}).to_csv(ROOT / "data" / "universe.csv", index=False)


(DATA / "company_tickers.json").write_text(json.dumps({t: {"ticker": t, "cik_str": c} for t, c in CIKS.items()}))
pd.DataFrame({"ticker": ["CCC", "NEW"], "status": ["VERIFIED"] * 2}).to_csv(DATA / "founders.csv", index=False)
pd.to_pickle({"filing-1": [{"issuer_cik": 4, "owner_cik": 99, "officer": True, "director": False, "code": "P",
                            "acq_disp": "A", "plan_10b5_1": False, "shares": 5000.0, "price": 10.0,
                            "date": "2026-12-01", "filed": "2026-12-02"}]}, DATA / "form4_filings.pkl")
pd.DataFrame([{"tag": S.RND[c == 4], "year": 2025, "cik": c, "end": "2025-12-31", "val": rd}      # DDA uses the second name
              for c, rd in [(1, 10.0), (2, 300.0), (4, 40.0), (5, 0.0), (6, 5.0), (7, 20.0)]]).to_pickle(DATA / "rnd_frames.pkl")
pd.DataFrame([{"tag": "Assets", "period": "CY2025Q4I", "cik": 2, "end": "2025-12-31", "val": 5000.0}]).to_pickle(
    ROOT / "research" / "data" / "round7_fundamentals.pkl")
pd.Series(100.0, index=[1, 2, 3, 4, 5, 6]).to_pickle(DATA / "shares_frames.pkl")


class Yahoo:
    """Gives `answers` one after the other, and the last one again and again. Notes what it was asked."""
    def __init__(self, *answers):
        self.answers, self.asked = answers, []

    def download(self, tickers, **how):
        closes = self.answers[min(len(self.asked), len(self.answers) - 1)].reindex(columns=tickers)
        self.asked.append(list(tickers))
        return pd.concat({"Close": closes, "Volume": closes}, axis=1)


def build(yahoo, asof="2026-12-18", today=STOCKS, **kw):
    """S.build() for STOCKS, with a pretend Yahoo and `today` as today's S&P lists (or the error that they give):
    (scores or the error, downloads of the list, what it printed)."""
    def new_list():
        if isinstance(today, Exception):
            raise today
        stock_list(today)
    stock_list(STOCKS)
    with mock.patch.object(yf, "download", yahoo.download), mock.patch.object(D.time, "sleep"), \
            mock.patch.object(D, "_download_universe", side_effect=new_list) as lists, \
            contextlib.redirect_stdout(io.StringIO()) as printed:
        try:
            result = S.build(asof, **kw)["score"].to_dict()
        except SystemExit as e:
            result = str(e)
    return result, lists.call_count, printed.getvalue()


def files():
    return {p: p.read_bytes() for p in ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


# ---------------------------------------------------------------- nothing is lost
yahoo = Yahoo(CLOSES)
result, lists, _ = build(yahoo)
expect("all prices there: signal built, and only the prices it uses are asked for", (result, lists) == (SCORES, 0)
       and yahoo.asked == [NEEDED])
value = pd.read_csv(DATA / "signal.csv", index_col="ticker")["rd_me"]
expect("the last close counts, and two share classes are valued at the first one's", value["BBB"] == 0.3
       and value["DDA"] == value["DDB"] == 0.04)
late = CLOSES.copy()
late.iloc[-1] = np.nan
expect("today's closes not out yet: the ones before count", build(Yahoo(late))[0] == SCORES)
yahoo = Yahoo(CLOSES.assign(CCC=np.nan, DDB=np.nan, EEE=np.nan, FFF=np.nan))
expect("no price for stocks that need none: it makes no difference", build(yahoo)[:2] == (SCORES, 0) and len(yahoo.asked) == 1)

# ---------------------------------------------------------------- equal scores
filings = pd.read_pickle(DATA / "form4_filings.pkl")
buy = filings["filing-1"][0]
pd.to_pickle({**filings, "filing-2": [{**buy, "issuer_cik": 5}], "filing-3": [{**buy, "issuer_cik": 7, "filed": "2026-12-03"}]},
             DATA / "form4_filings.pkl")
result, *_ = build(Yahoo(CLOSES))
expect("equal scores: the more recent insider filing first, then the higher R&D by market value",
       [(t, s) for t, s in result.items() if s == 3.0] == [("FFF", 3.0), ("DDA", 3.0), ("DDB", 3.0), ("EEE", 3.0)]
       and list(pd.read_csv(DATA / "signal.csv")["ticker"]) == list(result))
pd.to_pickle(filings, DATA / "form4_filings.pkl")

# ---------------------------------------------------------------- Yahoo loses a price, and has it a moment later
for case, first in [("two failed downloads", CLOSES.assign(BBB=np.nan, DDA=np.nan)),
                    ("two prices of zero", CLOSES.assign(BBB=0.0, DDA=0.0)),
                    ("every download failed", CLOSES.iloc[:0])]:
    yahoo = Yahoo(first, CLOSES)
    result, lists, _ = build(yahoo)
    expect(f"lost once, {case}: the same signal, after a second request for the missing ones", (result, lists) == (SCORES, 0)
           and yahoo.asked == [NEEDED, NEEDED if len(first) == 0 else ["BBB", "DDA"]])

# ---------------------------------------------------------------- no price twice, and still on today's list
before = files()
for case, closes, missing in [("one stock", CLOSES.assign(BBB=np.nan), "1 stock: BBB."),
                              ("two stocks", CLOSES.assign(AAA=np.nan, DDA=0.0), "2 stocks: AAA, DDA."),
                              ("every download failed", CLOSES.iloc[:0], "3 stocks: AAA, BBB, DDA.")]:
    result, lists, _ = build(Yahoo(closes), "2026-12-21")
    expect(f"lost twice, {case}: stops and says why",
           missing in result and "Still on the stock list" in result and lists == 1)
    expect(f"lost twice, {case}: the old signal stays, with its old date", files() == before)
result, lists, _ = build(Yahoo(CLOSES.assign(BBB=np.nan)), "2026-12-21", today=ConnectionError("no answer from Wikipedia"))
expect("the list can't be downloaded either: stops, and says why",
       "1 stock: BBB." in result and "ConnectionError: no answer from Wikipedia" in result and files() == before)
limit = re.search(r"^MAX_SIGNAL_AGE_DAYS = (\d+)", (PROJECT / "trade_alpaca_b.py").read_text(), re.M).group(1)
expect("the error says how long the trader takes the old signal", f"more than {limit} days old" in result)
build(Yahoo(CLOSES), "2026-12-21")
expect("prices back: the next build replaces the old signal",
       json.loads((DATA / "signal_meta.json").read_text())["as_of"] == "2026-12-21")

# ---------------------------------------------------------------- taken over: never a price again, and off today's list
gone = CLOSES.assign(BBB=np.nan)
without = [t for t in STOCKS if t != "BBB"]
rest = {"DDA": 4.5, "DDB": 4.5, "CCC": 1.0}     # with BBB gone, DDA/DDB spend the most on R&D
result, lists, printed = build(Yahoo(gone), today=without)
expect("taken over: the signal is built without it", (result, lists) == (rest, 1))
expect("taken over: says what changed", "No longer on it: BBB. New: none.\n" in printed)
yahoo = Yahoo(gone, gone, CLOSES)
result, _, printed = build(yahoo, today=[*without, "NEW"])
expect("a new stock took its place: asked for, and scored", result == {**rest, "NEW": 1.0}
       and yahoo.asked == [NEEDED, ["BBB"], ["NEW"]] and "No longer on it: BBB. New: NEW.\n" in printed)
yahoo = Yahoo(gone, gone, gone.assign(NEW=np.nan), CLOSES)
result, *_ = build(yahoo, today=[*without, "NEW"])
expect("the new stock's price is lost once: asked for again as well", result == {**rest, "NEW": 1.0}
       and yahoo.asked == [NEEDED, ["BBB"], ["NEW"], ["NEW"]])
result, *_ = build(Yahoo(CLOSES.assign(AAA=np.nan, BBB=np.nan, NEW=np.nan)), today=[*without, "NEW"])
expect("one lost, one taken over, one new without a price: names the two on the list", "2 stocks: AAA, NEW." in result)
yahoo = Yahoo(CLOSES.assign(DDA=np.nan))
result, *_ = build(yahoo, today=[t for t in STOCKS if t != "DDA"])
expect("one share class is gone: the other one's price is asked for", yahoo.asked == [NEEDED, ["DDA"], ["DDB"]]
       and result == {"DDB": 3.0, "BBB": 1.5, "CCC": 1.0})

# ---------------------------------------------------------------- the first run of a month, and the real command
pd.Series(100.0, index=[1, 4]).to_pickle(DATA / "shares_frames.pkl")      # last month BBB had no number of shares yet
counts = json.dumps({"data": [{"cik": c, "end": "2025-12-31", "val": 100.0} for c in range(1, 7)]})
yahoo = Yahoo(CLOSES)
with mock.patch.object(S.F, "get", lambda url: counts):
    result, *_ = build(yahoo, refresh=True)
expect("--refresh: the new numbers of shares decide which prices are needed", result == SCORES and yahoo.asked == [NEEDED])

# A stand-in for yfinance next to signals.py, so found before the installed one. It has no prices, and doesn't wait.
(ROOT / "insider_founder" / "yfinance.py").write_text(
    "import time\n\nimport pandas as pd\n\ntime.sleep = lambda seconds: None\n\n\ndef download(tickers, **kw):\n"
    "    none = pd.DataFrame(columns=tickers, dtype=float)\n    return pd.concat({'Close': none, 'Volume': none}, axis=1)\n")
with (ROOT / "data.py").open("a") as f:
    f.write("\n_download_universe = dict\n")        # the list stays as it is
stock_list(STOCKS)
run = subprocess.run([sys.executable, S.__file__, "build"], capture_output=True, text=True)
expect("run as a program: exit code 1, and the error names the stocks",
       run.returncode == 1 and "3 stocks: AAA, BBB, DDA." in run.stderr)

print(f"\n{'ALL PASSED' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
