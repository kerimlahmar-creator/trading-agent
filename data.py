"""Universe and price data.

Universe:   current S&P 500 + S&P 400 constituents (a proxy for US large + mid caps). The live agent
            trades this list; load_universe(refresh_monthly=True) re-downloads it once a month.
Membership: point-in-time S&P 500 + 400 membership for backtests (load_membership). Backtesting on
            today's list plants future winners in the past and roughly doubled the backtest's CAGR
            (research/REPORT.md, section 5 H2). load_index_membership keeps each index separately, and
            pit_eligible(membership, mandate) applies a mode's universe.indices (e.g. S&P 500 only).
Prices:     daily split/dividend-adjusted closes and volume from Yahoo Finance.
Benchmarks: SPY, QQQ, RSP, MTUM, SPMO and the 13-week T-bill yield, for grading (load_benchmarks).

Everything is cached under data/. Delete the cache files to force a refresh.
"""
import bisect
import time
import warnings
from datetime import datetime
from io import StringIO
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

warnings.filterwarnings("ignore", message=".*OpenSSL.*")
import yfinance as yf  # noqa: E402

DATA_DIR = Path(__file__).with_name("data")
UNIVERSE_PATH = DATA_DIR / "universe.csv"
SNAPSHOT_DIR = DATA_DIR / "universe_snapshots"
PRICES_PATH = DATA_DIR / "prices.pkl"
MEMBERSHIP_PATH = DATA_DIR / "membership.pkl"
INDEX_MEMBERSHIP_PATH = DATA_DIR / "membership_by_index.pkl"
REMOVED_PRICES_PATH = DATA_DIR / "prices_removed.pkl"
BENCHMARK_PATH = DATA_DIR / "benchmarks.pkl"
BENCHMARKS = ["SPY", "QQQ"]
GRADING_BENCHMARKS = ["SPY", "QQQ", "RSP", "MTUM", "SPMO", "^IRX"]   # ^IRX = 13-week T-bill yield (%)
HEADERS = {"User-Agent": "Mozilla/5.0 research-script"}
PAUSE = 90      # seconds before Yahoo is asked for missing prices again; asked at once, it loses even more
INDEX_PAGES = {
    "sp500": "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
    "sp400": "https://en.wikipedia.org/wiki/List_of_S%26P_400_companies",
}
# Wikipedia dropped the S&P 500 change table from the live page in 2026; this is the last revision
# (2026-02-24) that has it. Later S&P 500 changes are inferred from today's "Date added" column.
SP500_CHANGES_OLDID = 1340186477
SP500_CHANGES_CUTOFF = pd.Timestamp("2026-02-24")
YAHOO_SECTOR = {"Technology": "Information Technology", "Healthcare": "Health Care",
                "Financial Services": "Financials", "Consumer Cyclical": "Consumer Discretionary",
                "Consumer Defensive": "Consumer Staples", "Basic Materials": "Materials",
                "Communication Services": "Communication Services", "Energy": "Energy",
                "Industrials": "Industrials", "Real Estate": "Real Estate", "Utilities": "Utilities"}


def _read_constituents(url):
    html = requests.get(url, headers=HEADERS, timeout=30).text
    for table in pd.read_html(StringIO(html)):
        cols = {c: str(c).lower() for c in table.columns}
        sym = next((c for c, l in cols.items() if l in ("symbol", "ticker symbol", "ticker")), None)
        sec = next((c for c, l in cols.items() if "sector" in l), None)
        name = next((c for c, l in cols.items() if l in ("security", "company")), None)
        if sym is not None and sec is not None:
            out = table[[sym, name, sec]] if name is not None else table[[sym, sec]]
            out.columns = ["ticker", "name", "sector"] if name is not None else ["ticker", "sector"]
            return out
    raise ValueError(f"No constituents table found at {url}")


def _download_universe():
    frames = []
    for index, url in INDEX_PAGES.items():
        df = _read_constituents(url)
        df["index"] = index
        frames.append(df)
    uni = pd.concat(frames, ignore_index=True)
    # Yahoo uses '-' for share classes (BRK.B -> BRK-B). A footnote is not part of the ticker (TXCP[35] -> TXCP).
    uni["ticker"] = (uni["ticker"].astype(str).str.replace(r"\[.*?\]", "", regex=True).str.strip()
                     .str.replace(".", "-", regex=False))
    uni = uni.drop_duplicates("ticker").reset_index(drop=True)
    if len(uni) < 800:   # both lists together are ~900 names; a short read means the page changed
        raise ValueError(f"only {len(uni)} constituents parsed")
    DATA_DIR.mkdir(exist_ok=True)
    SNAPSHOT_DIR.mkdir(exist_ok=True)
    uni.to_csv(SNAPSHOT_DIR / f"{datetime.now(ZoneInfo('America/New_York')).date()}.csv", index=False)
    uni.to_csv(UNIVERSE_PATH, index=False)
    return uni


def _saved_this_month(path):
    saved = datetime.fromtimestamp(path.stat().st_mtime, ZoneInfo("America/New_York"))
    now = datetime.now(ZoneInfo("America/New_York"))
    return (saved.year, saved.month) == (now.year, now.month)


def load_universe(refresh=False, refresh_monthly=False):
    """Today's S&P 500 + 400 list.

    refresh_monthly: re-download when the cached list was saved in an earlier calendar month, so the
    live agent follows index additions and deletions. Each download is also kept as a dated snapshot
    in data/universe_snapshots/. A failed refresh keeps the cached list. When the list changes,
    df.attrs["changes"] = {"added": [...], "removed": [...]}.
    """
    if UNIVERSE_PATH.exists() and not refresh:
        cached = pd.read_csv(UNIVERSE_PATH)
        if not refresh_monthly or _saved_this_month(UNIVERSE_PATH):
            return cached
        try:
            uni = _download_universe()
        except Exception as e:  # network or page-format problem: trade on the cached list
            warnings.warn(f"Universe refresh failed ({type(e).__name__}: {e}); using the cached list")
            return cached
        old, new = set(cached["ticker"]), set(uni["ticker"])
        uni.attrs["changes"] = {"added": sorted(new - old), "removed": sorted(old - new)}
        return uni
    return _download_universe()


def _last_complete_session():
    """Drop today's bar if the US market hasn't closed yet."""
    now = datetime.now(ZoneInfo("America/New_York"))
    today = pd.Timestamp(now.date())
    closed = now.hour > 16 or (now.hour == 16 and now.minute >= 15)
    return today if closed else today - pd.Timedelta(days=1)


def _drop_incomplete_tail(close, volume, min_coverage=0.9):
    """Yahoo sometimes publishes a day's volume before its closes. Drop trailing days where most
    closes are missing so a half-published bar is never mistaken for real prices."""
    while len(close) and close.iloc[-1].notna().mean() < min_coverage:
        close, volume = close.iloc[:-1], volume.iloc[:-1]
    return close, volume


def download(tickers, **period):
    """(close, volume) from Yahoo, with a column for every stock that it has a price for.

    It loses some at random, and yfinance doesn't raise when a download fails, so the missing ones are asked for twice.
    """
    def ask(tickers, threads):
        raw = yf.download(tickers, auto_adjust=True, progress=False, group_by="column", threads=threads, **period)
        close = raw["Close"].where(raw["Close"] > 0).dropna(axis=1, how="all")
        return close, raw["Volume"][close.columns]

    close, volume = ask(tickers, True)
    missing = [t for t in tickers if t not in close]
    if missing:
        print(f"No price from Yahoo for {len(missing)} of {len(tickers)} stocks. Asking again in {PAUSE} seconds: "
              f"{', '.join(missing)}", flush=True)
        time.sleep(PAUSE)
        close2, volume2 = ask(missing, False)       # one at a time
        # In the usual order again, as if none had been missing.
        close = close.join(close2, how="outer").sort_index(axis=1)
        volume = volume.join(volume2, how="outer").sort_index(axis=1)
    return close, volume


def load_prices(tickers, start="2013-06-01", refresh=False, path=PRICES_PATH, max_age_days=4):
    """Return (close, volume) DataFrames indexed by date, one column per ticker."""
    tickers = sorted(set(tickers) | set(BENCHMARKS))
    if path.exists() and not refresh:
        close, volume = _drop_incomplete_tail(*pd.read_pickle(path))
        # The trader (max_age_days=0) needs the last day's price, and Yahoo may have one that it lost before.
        missing = [t for t in tickers if t not in close.columns or not max_age_days and pd.isna(close[t].iloc[-1])]
        stale = close.index[-1] < _last_complete_session() - pd.Timedelta(days=max_age_days)
        if not missing and not stale:
            return close, volume
    close, volume = download(tickers, start=start)
    cutoff = _last_complete_session()
    close, volume = close.loc[:cutoff], volume.loc[:cutoff]
    close = close.dropna(axis=1, how="all")
    volume = volume[close.columns]
    close, volume = _drop_incomplete_tail(close, volume)
    if close.empty:
        raise RuntimeError("Yahoo gave no prices at all")    # saved, they would stop every later run too
    DATA_DIR.mkdir(exist_ok=True)
    pd.to_pickle((close, volume), path)
    return close, volume


# ---------------------------------------------------------------- point-in-time membership

class Membership:
    """Which tickers were in the S&P 500 or S&P 400 on a given date.

    spans: {ticker: [(start, end), ...]}, start inclusive, end exclusive; None = open-ended
    (start None means the ticker was a member before the change tables begin).
    """

    def __init__(self, spans, sectors, built):
        self.spans, self.sectors, self.built = spans, sectors, built
        cuts = sorted({d for s in spans.values() for span in s for d in span if d is not None})
        self._starts = [pd.Timestamp.min] + cuts
        self._sets = [frozenset(t for t, s in spans.items() if any(self._active(span, d) for span in s))
                      for d in self._starts]

    @staticmethod
    def _active(span, d):
        start, end = span
        return (start is None or start <= d) and (end is None or d < end)

    def members_on(self, date):
        return self._sets[bisect.bisect_right(self._starts, pd.Timestamp(date)) - 1]

    def tickers_since(self, date):
        """Every ticker that was a member at any time on or after `date`."""
        return _tickers_since(self.spans, date)


def _tickers_since(spans, date):
    d = pd.Timestamp(date)
    return sorted(t for t, s in spans.items() if any(end is None or end > d for _, end in s))


def _change_table(tab):
    tab = tab.copy()
    tab.columns = ["date", "add", "add_name", "rem", "rem_name", "reason"]
    tab["date"] = pd.to_datetime(tab["date"].astype(str).str.replace(r"\[.*\]", "", regex=True), errors="coerce")

    def norm(t):
        t = str(t).strip()
        return t.replace(".", "-") if t and t.lower() != "nan" else None
    tab["add"], tab["rem"] = tab["add"].map(norm), tab["rem"].map(norm)
    return [(r.date, r.add, r.rem) for r in tab.dropna(subset=["date"]).itertuples()]


def _spans(current, changes):
    """Rebuild membership spans by replaying changes backwards from today's list."""
    spans, open_ = {}, {t: [None, None] for t in current}
    for d, add, rem in sorted(changes, key=lambda c: c[0], reverse=True):
        if add and add in open_:
            span = open_.pop(add)
            span[0] = d
            spans.setdefault(add, []).append(tuple(span))
        if rem and rem not in open_:
            open_[rem] = [None, d]
    for t, span in open_.items():
        spans.setdefault(t, []).append(tuple(span))
    return spans


def _tables(url, params=None):
    return pd.read_html(StringIO(requests.get(url, params=params, headers=HEADERS, timeout=30).text))


def _norm_symbols(s):
    return s.astype(str).str.strip().str.replace(".", "-", regex=False)


def _sp500_spans():
    old500 = _tables("https://en.wikipedia.org/w/index.php",
                     {"title": "List of S&P 500 companies", "oldid": SP500_CHANGES_OLDID})
    live500 = _tables(INDEX_PAGES["sp500"])[0]
    norm = _norm_symbols
    cur500, cut500 = set(norm(live500["Symbol"])), set(norm(old500[0]["Symbol"]))
    ch500 = _change_table(old500[1])
    added = pd.to_datetime(pd.Series(live500["Date added"].values, index=norm(live500["Symbol"])), errors="coerce")
    recent = added[(added > SP500_CHANGES_CUTOFF) & added.index.isin(cur500 - cut500)].sort_values()
    ch500 += [(d, t, None) for t, d in recent.items()]
    # Removals since the cutoff have no published date here: pair them with the additions in order.
    fallback = recent.iloc[-1] if len(recent) else pd.Timestamp.today().normalize()
    ch500 += [(recent.iloc[k] if k < len(recent) else fallback, None, t)
              for k, t in enumerate(sorted(cut500 - cur500))]
    return _spans(cur500, ch500)


def _sp400_spans():
    live400 = _tables(INDEX_PAGES["sp400"])
    return _spans(set(_norm_symbols(live400[0]["Symbol"])), _change_table(live400[1]))


def _build_membership(old):
    spans500, spans400 = _sp500_spans(), _sp400_spans()
    spans = {t: spans500.get(t, []) + spans400.get(t, []) for t in set(spans500) | set(spans400)}

    # Prices and sectors for names that have left both indexes (needed to backtest honestly).
    uni = load_universe()
    gone = [t for t in _tickers_since(spans, "2013-06-01") if t not in set(uni["ticker"])]
    raw = yf.download(gone, start="2013-06-01", auto_adjust=True, progress=False, threads=True,
                      group_by="column")
    close = raw["Close"].dropna(axis=1, how="all")
    volume = raw["Volume"][close.columns]
    pd.to_pickle((close, volume), REMOVED_PRICES_PATH)
    known = old.sectors if old is not None else pd.Series(dtype=str)
    sectors = {}
    for t in close.columns:
        if t in known.index:
            sectors[t] = known[t]
            continue
        try:
            sectors[t] = YAHOO_SECTOR.get(yf.Ticker(t).info.get("sector"), "Unknown")
        except Exception:
            sectors[t] = "Unknown"
    return Membership(spans, pd.Series(sectors, dtype=str), pd.Timestamp.today().normalize())


def load_membership(refresh=False, max_age_days=31):
    """Point-in-time S&P 500 + 400 membership (cached in data/membership.pkl, rebuilt monthly).

    Built from Wikipedia's index change tables, which cite S&P Dow Jones Indices announcements.
    Known limits: some changes are missing from the tables, and removed companies that were acquired
    or went bankrupt usually have no Yahoo prices, so a little survivorship bias remains.
    """
    old = pd.read_pickle(MEMBERSHIP_PATH) if MEMBERSHIP_PATH.exists() else None
    fresh = old is not None and (pd.Timestamp.today() - old.built).days <= max_age_days
    if fresh and not refresh and REMOVED_PRICES_PATH.exists():
        return old
    try:
        mem = _build_membership(old)
    except Exception as e:
        if old is None:
            raise
        warnings.warn(f"Membership rebuild failed ({type(e).__name__}: {e}); using the cached copy")
        return old
    DATA_DIR.mkdir(exist_ok=True)
    pd.to_pickle(mem, MEMBERSHIP_PATH)
    return mem


def load_index_membership(refresh=False, max_age_days=31):
    """Point-in-time membership of each index on its own: {"built", "sp500": Membership, "sp400": Membership}.

    For modes that trade part of the universe (mandate universe.indices). Built from the same Wikipedia change
    tables as load_membership (no price downloads), cached in data/membership_by_index.pkl, rebuilt monthly.
    """
    old = pd.read_pickle(INDEX_MEMBERSHIP_PATH) if INDEX_MEMBERSHIP_PATH.exists() else None
    if old is not None and not refresh and (pd.Timestamp.today() - old["built"]).days <= max_age_days:
        return old
    try:
        built, none = pd.Timestamp.today().normalize(), pd.Series(dtype=str)
        out = {"built": built, "sp500": Membership(_sp500_spans(), none, built),
               "sp400": Membership(_sp400_spans(), none, built)}
    except Exception as e:
        if old is None:
            raise
        warnings.warn(f"Index membership rebuild failed ({type(e).__name__}: {e}); using the cached copy")
        return old
    DATA_DIR.mkdir(exist_ok=True)
    pd.to_pickle(out, INDEX_MEMBERSHIP_PATH)
    return out


def pit_eligible(membership, mandate, by_index=None):
    """eligible(date) -> the tickers a mode may trade that day in a point-in-time backtest: S&P 500 + 400 members,
    narrowed to the mandate's universe.indices when it names only some of them (e.g. [sp500]). A narrowed universe
    is intersected with `membership`, so it never adds names the combined history doesn't have."""
    indices = mandate["universe"].get("indices")
    if not indices or set(indices) >= set(INDEX_PAGES):
        return membership.members_on
    unknown = set(indices) - set(INDEX_PAGES)
    if unknown:
        raise ValueError(f"universe.indices: unknown index {sorted(unknown)}; known: {sorted(INDEX_PAGES)}")
    parts = [(by_index or load_index_membership())[k] for k in indices]
    return lambda d: membership.members_on(d) & frozenset().union(*(p.members_on(d) for p in parts))


def load_backtest_data(refresh=False):
    """(close, volume, sectors, membership) for point-in-time backtests: today's members plus every
    removed member that Yahoo still has prices for."""
    uni = load_universe()
    mem = load_membership(refresh=refresh)
    close, volume = load_prices(uni["ticker"])
    gone_close, gone_volume = pd.read_pickle(REMOVED_PRICES_PATH)
    extra = [t for t in gone_close.columns if t not in close.columns]
    close = pd.concat([close, gone_close[extra].reindex(close.index)], axis=1)
    volume = pd.concat([volume, gone_volume[extra].reindex(volume.index)], axis=1)
    today = uni.set_index("ticker")["sector"]
    sectors = pd.concat([today, mem.sectors[~mem.sectors.index.isin(today.index)]])
    return close, volume, sectors[sectors.index.isin(close.columns)], mem


def load_benchmarks(refresh=False, max_age_days=4):
    """Daily closes for the grading benchmarks; ^IRX is the 13-week T-bill yield in percent."""
    if BENCHMARK_PATH.exists() and not refresh:
        b = pd.read_pickle(BENCHMARK_PATH)
        if b.index[-1] >= _last_complete_session() - pd.Timedelta(days=max_age_days):
            return b
    b = yf.download(GRADING_BENCHMARKS, start="2013-06-01", auto_adjust=True, progress=False,
                    threads=True, group_by="column")["Close"]
    b = b.loc[:_last_complete_session()]
    DATA_DIR.mkdir(exist_ok=True)
    b.to_pickle(BENCHMARK_PATH)
    return b


def risk_free_daily(bench, index):
    """Daily risk-free return from the 13-week T-bill yield, aligned to `index`."""
    return (bench["^IRX"].reindex(index).ffill().bfill() / 100 / 252).fillna(0)


if __name__ == "__main__":
    uni = load_universe(refresh=True)
    print(f"Universe: {len(uni)} tickers")
    print(uni.groupby("sector").size().sort_values(ascending=False).to_string())
    close, volume = load_prices(uni["ticker"], refresh=True)
    print(f"Prices: {close.shape[1]} tickers, {close.index[0].date()} to {close.index[-1].date()}")
    missing = sorted(set(uni["ticker"]) - set(close.columns))
    if missing:
        print(f"No price data for {len(missing)}: {', '.join(missing[:20])}")
