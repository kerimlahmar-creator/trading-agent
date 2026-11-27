"""Point-in-time S&P 500 + S&P 400 membership, to measure the agent's look-ahead/survivorship bias.

Sources (Wikipedia, which cites S&P Dow Jones Indices announcements):
  - S&P 500 change table from the 2026-02-24 revision of "List of S&P 500 companies" (the table was
    later removed from the live page); changes after that date are inferred from today's
    "Date added" column and from members that disappeared.
  - S&P 400 change table from the live "List of S&P 400 companies" page (back to 2012).
Membership is rebuilt backwards from today's lists: before each change, the added ticker is taken
out and the removed ticker is put back.

Limits: removed companies that were acquired or went bankrupt usually have no Yahoo prices, so
they are still missing (residual survivorship bias); some recycled tickers may map to the wrong
company. Output: research/data/pit_membership.pkl and pit_prices.pkl
"""
import sys
import warnings
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import yfinance as yf  # noqa: E402

from data import load_universe  # noqa: E402

D = Path(__file__).with_name("data")
H = {"User-Agent": "Mozilla/5.0 research-script"}
SP500_OLDID = 1340186477          # 2026-02-24 revision that still has the change table
YAHOO_SECTOR = {"Technology": "Information Technology", "Healthcare": "Health Care",
                "Financial Services": "Financials", "Consumer Cyclical": "Consumer Discretionary",
                "Consumer Defensive": "Consumer Staples", "Basic Materials": "Materials",
                "Communication Services": "Communication Services", "Energy": "Energy",
                "Industrials": "Industrials", "Real Estate": "Real Estate", "Utilities": "Utilities"}


def norm(t):
    return str(t).strip().replace(".", "-") if pd.notna(t) and str(t).strip() not in ("", "nan") else None


def tables(url, params=None):
    return pd.read_html(StringIO(requests.get(url, params=params, headers=H, timeout=30).text))


def changes_from(tab):
    tab.columns = ["date", "add", "add_name", "rem", "rem_name", "reason"]
    tab["date"] = pd.to_datetime(tab["date"].astype(str).str.replace(r"\[.*\]", "", regex=True), errors="coerce")
    tab["add"], tab["rem"] = tab["add"].map(norm), tab["rem"].map(norm)
    return tab.dropna(subset=["date"])[["date", "add", "rem"]]


def build():
    uni = load_universe()
    old = tables("https://en.wikipedia.org/w/index.php",
                 {"title": "List of S&P 500 companies", "oldid": SP500_OLDID})
    live500 = tables("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies")[0]
    live400 = tables("https://en.wikipedia.org/wiki/List_of_S%26P_400_companies")
    ch500 = changes_from(old[1].copy())
    ch400 = changes_from(live400[1].copy())

    cur500 = set(live500["Symbol"].map(norm))
    feb500 = set(old[0]["Symbol"].map(norm))
    cutoff = pd.Timestamp("2026-02-24")
    added = pd.to_datetime(live500.set_index(live500["Symbol"].map(norm))["Date added"], errors="coerce")
    recent_adds = added[(added > cutoff) & added.index.isin(cur500 - feb500)].sort_values()
    recent_rems = sorted(feb500 - cur500)
    extra = [{"date": d, "add": t, "rem": None} for t, d in recent_adds.items()]
    fallback = recent_adds.iloc[-1] if len(recent_adds) else pd.Timestamp("2026-09-01")
    extra += [{"date": recent_adds.iloc[k] if k < len(recent_adds) else fallback, "add": None, "rem": t}
              for k, t in enumerate(recent_rems)]
    ch500 = pd.concat([ch500, pd.DataFrame(extra)], ignore_index=True)

    cur400 = set(live400[0]["Symbol"].map(norm))
    days = pd.bdate_range("2013-01-01", pd.Timestamp.today())

    def membership(current, ch):
        ch = ch.sort_values("date", ascending=False)
        mem, out, j = set(current), {}, 0
        rows = ch.to_dict("records")
        for d in days[::-1]:
            while j < len(rows) and rows[j]["date"] > d:
                if rows[j]["add"]:
                    mem.discard(rows[j]["add"])
                if rows[j]["rem"]:
                    mem.add(rows[j]["rem"])
                j += 1
            out[d] = frozenset(mem)
        return pd.Series(out).sort_index()

    m500, m400 = membership(cur500, ch500), membership(cur400, ch400)
    per_year = ch500[ch500["date"] >= "2013"].groupby(ch500["date"].dt.year).size()
    ever = set().union(*m500.values, *m400.values)
    missing_px = sorted(ever - set(uni["ticker"]))
    print(f"S&P 500 changes per year since 2013:\n{per_year.to_string()}")
    print(f"Tickers ever in S&P 500/400 since 2013: {len(ever)}; not in today's universe: {len(missing_px)}")

    raw = yf.download(missing_px, start="2013-06-01", auto_adjust=True, progress=False, threads=True,
                      group_by="column")
    close, volume = raw["Close"].dropna(axis=1, how="all"), raw["Volume"]
    volume = volume[close.columns]
    got = list(close.columns)
    print(f"Yahoo has prices for {len(got)} of {len(missing_px)} removed tickers")
    sectors = {}
    for t in got:
        try:
            sectors[t] = YAHOO_SECTOR.get(yf.Ticker(t).info.get("sector"), "Unknown")
        except Exception:
            sectors[t] = "Unknown"
    pd.to_pickle({"m500": m500, "m400": m400, "ch500": ch500, "ch400": ch400}, D / "pit_membership.pkl")
    pd.to_pickle({"close": close, "volume": volume, "sectors": pd.Series(sectors)}, D / "pit_prices.pkl")

    # sanity checks against well-known additions
    for t, d in (("TSLA", "2020-12-21"), ("SMCI", "2024-03-18"), ("PLTR", "2024-09-23"), ("SNDK", None)):
        first = next((dd for dd, s in m500.items() if t in s), None)
        print(f"  {t}: first S&P 500 day in rebuilt membership {first.date() if first is not None else None}"
              + (f" (expected {d})" if d else ""))


if __name__ == "__main__":
    build()
