"""Builds account B's ranked signal (insider_founder/STRATEGY.md): data/signal.csv, data/signal_meta.json, data/signal.md.

  .venv/bin/python insider_founder/signals.py build [--refresh]   (--refresh re-downloads share counts; monthly)

The innovation score needs a price for every company that spends on R&D and whose number of shares is known. If Yahoo gives
none for some, the build asks for those again. If a price is still missing, it downloads the stock list again, because a
stock that was taken over or renamed never gets one. If a stock on the new list has no price, the build stops with an
error, and the last signal stays.
"""
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / "data"
sys.path[:0] = [str(HERE), str(ROOT)]
import sec_form4 as F  # noqa: E402
from data import download, load_universe  # noqa: E402

W_INSIDER, W_INNOV, W_FOUNDER = 3.0, 1.5, 1.0
MIN_VALUE, WINDOW, FRESH, CLUSTER_DAYS = 25_000, 180, 90, 3
LAG = pd.Timedelta(days=90)
SHARES = DATA / "shares_frames.pkl"
RND = ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"]


def universe():
    return pd.read_csv(ROOT / "data" / "universe.csv")["ticker"].tolist()


def cik_tickers(tickers):
    cmap = F.ticker_ciks()
    out = {}
    for t in tickers:
        if t in cmap:
            out.setdefault(cmap[t], []).append(t)
    return out


def insider(asof, by_cik):
    df = F.transactions()
    cols = ["insider", "cluster", "n_insiders", "latest_filed", "buy_value"]
    if df.empty:
        return pd.DataFrame(columns=cols)
    q = df[(df["code"] == "P") & (df["acq_disp"] == "A") & (df["officer"].fillna(False) | df["director"].fillna(False))
           & ~df["plan_10b5_1"].fillna(False) & (df["value"] >= MIN_VALUE)
           & (df["filed"] > asof - pd.Timedelta(days=WINDOW)) & (df["filed"] <= asof)].copy()
    rows = {}
    for cik, g in q.groupby("issuer_cik"):
        owners = g.groupby("owner_cik")["date"].min().sort_values()
        dates = owners.to_numpy()
        cluster = any((dates[j] - dates[j - 1]) <= np.timedelta64(CLUSTER_DAYS, "D") for j in range(1, len(dates)))
        latest = g["filed"].max()
        base = 2.0 if cluster else 1.0
        score = base * (1.0 if (asof - latest).days <= FRESH else 0.5)
        for t in by_cik.get(int(cik), []):
            rows[t] = {"insider": score, "cluster": bool(cluster), "n_insiders": int(len(owners)),
                       "latest_filed": latest.date().isoformat(), "buy_value": float(g["value"].sum())}
    return pd.DataFrame.from_dict(rows, orient="index", columns=cols)


def shares(refresh=False):
    """Cover-page shares outstanding per company from the latest dei frames (cached; `refresh` re-downloads)."""
    if SHARES.exists() and not refresh:
        return pd.read_pickle(SHARES)
    rows = []
    y = date.today().year
    for per in (f"CY{y}Q2I", f"CY{y}Q1I", f"CY{y - 1}Q4I", f"CY{y - 1}Q3I"):
        body = F.get(f"https://data.sec.gov/api/xbrl/frames/dei/EntityCommonStockSharesOutstanding/shares/{per}.json")
        if body:
            rows += [{"period": per, "cik": int(x["cik"]), "end": x["end"], "val": float(x["val"])} for x in json.loads(body)["data"]]
    df = pd.DataFrame(rows).sort_values("end").drop_duplicates("cik", keep="last").set_index("cik")["val"]
    df.to_pickle(SHARES)
    return df


def innovation(asof, by_cik, prices):
    rd = pd.read_pickle(DATA / "rnd_frames.pkl")
    rd["end"] = pd.to_datetime(rd["end"])
    rd = rd[rd["end"] + LAG <= asof]
    pick = lambda tags: (rd[rd["tag"].isin(tags)].assign(pref=lambda x: x["tag"].map({t: i for i, t in enumerate(tags)}))  # noqa: E731
                         .sort_values(["pref", "end"]).drop_duplicates(["cik", "year"], keep="first").set_index(["cik", "year"])["val"])
    rnd = pick(RND)
    rev = pick(["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"])
    a = pd.read_pickle(ROOT / "research" / "data" / "round7_fundamentals.pkl")
    a = a[a["tag"] == "Assets"].copy()
    a["year"] = a["period"].str.slice(2, 6).astype(int)
    assets = a.sort_values("end").drop_duplicates(["cik", "year"], keep="last").set_index(["cik", "year"])["val"]
    sh = shares()
    rows = {}
    for cik, tickers in by_cik.items():
        if cik not in rnd.index.get_level_values(0):
            continue
        r = rnd.loc[cik]
        y = r.index.max()
        x = r[y]
        if x <= 0 or cik not in sh.index:
            continue
        me = sh[cik] * float(prices[tickers[0]])
        ass, sal = assets.get((cik, y), np.nan), rev.get((cik, y), np.nan)
        x0, ass0 = r.get(y - 1, np.nan), assets.get((cik, y - 1), np.nan)
        eber = bool(ass > 0 and sal > 0 and x / ass >= 0.05 and x / sal >= 0.05 and x0 > 0 and x / x0 - 1 >= 0.05
                    and ass0 > 0 and (x / ass) / (x0 / ass0) - 1 >= 0.05)
        for t in tickers:
            rows[t] = {"rd_me": x / me if me > 0 else np.nan, "rd_year": int(y), "eberhart": eber}
    df = pd.DataFrame.from_dict(rows, orient="index", columns=["rd_me", "rd_year", "eberhart"])
    if df.empty:
        return df.assign(innovation=[])
    top = df["rd_me"] >= df["rd_me"].quantile(0.8)
    df["innovation"] = top.astype(float) + 0.5 * df["eberhart"].astype(float)
    return df


def founders():
    p = DATA / "founders.csv"
    if not p.exists():
        return pd.Series(dtype=float)
    f = pd.read_csv(p)
    f = f[f["status"].isin(["VERIFIED", "LIKELY"])]
    return pd.Series(1.0, index=f["ticker"].str.replace(".", "-", regex=False).str.upper())


def rnd_stocks(tickers):
    """The stocks whose price the signal uses: one for each company that spends on R&D and whose shares are counted."""
    rd = pd.read_pickle(DATA / "rnd_frames.pkl")
    spenders = set(rd.loc[rd["tag"].isin(RND) & (rd["val"] > 0), "cik"]) & set(shares().index)
    return [ts[0] for cik, ts in cik_tickers(tickers).items() if cik in spenders]


def latest_prices(tickers):
    close, _ = download(tickers, period="7d")
    return close.ffill().iloc[-1] if len(close) else pd.Series(dtype=float)      # no rows when every download failed


def stocks_and_prices():
    """The stock list, and the prices that the signal uses, or an error that names the stocks without one."""
    tickers = universe()
    needed = rnd_stocks(tickers)
    prices = latest_prices(needed)
    missing = [t for t in needed if t not in prices]
    if missing:
        # A stock that was taken over or renamed never gets a price again under its old ticker, and only today's S&P
        # lists show that it is gone. The trader downloads them once a month. That is too late, because its monthly
        # trades need a signal that is at most 4 days old.
        try:
            load_universe(refresh=True)
        except Exception as e:
            raise SystemExit(not_rebuilt(missing, "The stock list could not be downloaded again "
                                                  f"({type(e).__name__}: {e}).")) from e
        before, tickers = tickers, universe()
        print(f"Stock list downloaded again. No longer on it: {', '.join(t for t in before if t not in tickers) or 'none'}. "
              f"New: {', '.join(t for t in tickers if t not in before) or 'none'}.", flush=True)
        needed = rnd_stocks(tickers)
        new = [t for t in needed if t not in prices and t not in missing]
        if new:
            prices = pd.concat([prices, latest_prices(new)])
        missing = [t for t in needed if t not in prices]
        if missing:
            raise SystemExit(not_rebuilt(missing, "Still on the stock list, which was just downloaded again. If this goes "
                                                  "on, the stock was probably taken over or renamed, and Wikipedia's S&P "
                                                  "lists don't show it yet."))
    return tickers, prices


def not_rebuilt(missing, why):
    return (f"Signal not rebuilt, so the last one stays. Asked twice, Yahoo has no price for {len(missing)} "
            f"stock{'s' if len(missing) > 1 else ''}: {', '.join(missing)}.\n{why}\n"
            "The next run tries again. If the last signal gets more than 4 days old, the monthly trades wait.")


def build(asof=None, refresh=False):
    asof = pd.Timestamp(asof or date.today())
    shares(refresh)     # first, because they decide which prices are needed
    # Without its price a stock would lose its innovation score, and the monthly trades could be the wrong ones.
    tickers, prices = stocks_and_prices()
    by_cik = cik_tickers(tickers)
    ins, inn, fnd = insider(asof, by_cik), innovation(asof, by_cik, prices), founders()
    sig = pd.DataFrame(index=sorted(set(tickers)))
    sig = sig.join(ins).join(inn[["innovation", "rd_me", "eberhart"]] if not inn.empty else None)
    sig["founder"] = fnd.reindex(sig.index).fillna(0.0)
    sig[["insider", "innovation"]] = sig[["insider", "innovation"]].fillna(0.0)
    sig["score"] = W_INSIDER * sig["insider"] + W_INNOV * sig["innovation"] + W_FOUNDER * sig["founder"]
    pend = DATA / "pending_acquisitions.csv"
    if pend.exists():                       # deal-bound stocks track the offer price, not the business
        sig = sig.drop(index=[t for t in pd.read_csv(pend)["ticker"] if t in sig.index])
    sig = sig[sig["score"] > 0].copy()
    sig["_latest"] = pd.to_datetime(sig["latest_filed"]).fillna(pd.Timestamp("1900-01-01"))
    sig = sig.sort_values(["score", "_latest", "rd_me"], ascending=[False, False, False]).drop(columns="_latest")
    sig.index.name = "ticker"
    DATA.mkdir(exist_ok=True)
    sig.to_csv(DATA / "signal.csv")
    tx = F.transactions()
    meta = {"as_of": asof.date().isoformat(), "candidates": int(len(sig)), "with_insider": int((sig["insider"] > 0).sum()),
            "clusters": int(sig["cluster"].fillna(False).astype(bool).sum()), "with_innovation": int((sig["innovation"] > 0).sum()),
            "founders": int((sig["founder"] > 0).sum()), "universe": len(tickers),
            "latest_form4_filed": tx["filed"].max().date().isoformat() if not tx.empty else None,
            "patents": "not yet (no PatentsView key)"}
    (DATA / "signal_meta.json").write_text(json.dumps(meta, indent=1))
    top = sig.head(25)
    lines = [f"# Account B signal, {meta['as_of']}", "", json.dumps(meta), "",
             "| Rank | Ticker | Score | Insider | Cluster | Insiders | Latest Form 4 | Innovation | R&D/value | Founder |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for n, (t, r) in enumerate(top.iterrows(), 1):
        lines.append(f"| {n} | {t} | {r['score']:.1f} | {r['insider']:.1f} | {'yes' if r.get('cluster') is True else ''} | "
                     f"{'' if pd.isna(r.get('n_insiders')) else int(r['n_insiders'])} | {r.get('latest_filed') or ''} | "
                     f"{r['innovation']:.1f} | {'' if pd.isna(r.get('rd_me')) else f'{r.rd_me:.1%}'} | {'yes' if r['founder'] else ''} |")
    (DATA / "signal.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:3]))
    return sig


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(refresh="--refresh" in sys.argv)
