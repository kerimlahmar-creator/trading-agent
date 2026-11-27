"""Builds account B's ranked signal (insider_founder/STRATEGY.md): data/signal.csv, data/signal_meta.json, data/signal.md.

  .venv/bin/python insider_founder/signals.py build [--refresh]   (--refresh re-downloads share counts; monthly)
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
sys.path.insert(0, str(HERE))
import sec_form4 as F  # noqa: E402

W_INSIDER, W_INNOV, W_FOUNDER = 3.0, 1.5, 1.0
MIN_VALUE, WINDOW, FRESH, CLUSTER_DAYS = 25_000, 180, 90, 3
LAG = pd.Timedelta(days=90)
SHARES = DATA / "shares_frames.pkl"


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


def innovation(asof, by_cik, prices, refresh=False):
    rd = pd.read_pickle(DATA / "rnd_frames.pkl")
    rd["end"] = pd.to_datetime(rd["end"])
    rd = rd[rd["end"] + LAG <= asof]
    pick = lambda tags: (rd[rd["tag"].isin(tags)].assign(pref=lambda x: x["tag"].map({t: i for i, t in enumerate(tags)}))  # noqa: E731
                         .sort_values(["pref", "end"]).drop_duplicates(["cik", "year"], keep="first").set_index(["cik", "year"])["val"])
    rnd = pick(["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"])
    rev = pick(["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"])
    a = pd.read_pickle(ROOT / "research" / "data" / "round7_fundamentals.pkl")
    a = a[a["tag"] == "Assets"].copy()
    a["year"] = a["period"].str.slice(2, 6).astype(int)
    assets = a.sort_values("end").drop_duplicates(["cik", "year"], keep="last").set_index(["cik", "year"])["val"]
    sh = shares(refresh)
    rows = {}
    for cik, tickers in by_cik.items():
        if cik not in rnd.index.get_level_values(0):
            continue
        r = rnd.loc[cik]
        y = r.index.max()
        x = r[y]
        px = prices.reindex(tickers).dropna()
        if x <= 0 or cik not in sh.index or px.empty:
            continue
        me = sh[cik] * float(px.iloc[0])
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


def latest_prices(tickers):
    import yfinance as yf
    px = yf.download(tickers, period="7d", auto_adjust=True, progress=False)["Close"]
    return px.ffill().iloc[-1]


def build(asof=None, refresh=False):
    asof = pd.Timestamp(asof or date.today())
    tickers = universe()
    by_cik = cik_tickers(tickers)
    prices = latest_prices(tickers)
    ins, inn, fnd = insider(asof, by_cik), innovation(asof, by_cik, prices, refresh), founders()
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
