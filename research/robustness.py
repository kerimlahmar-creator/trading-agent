"""Robustness: is any difference between variants bigger than plain luck?

1. Rebalance-timing luck: rerun each key variant rebalancing on the k-th trading day of the
   month (k = 1..10). The spread across k is pure noise; a real improvement should beat the
   baseline for most k, not just k = 1.
2. Universe: S&P 500 only vs S&P 500 + 400 (point-in-time).
3. Attribution: which tickers explain the gap between the today's-universe and PIT backtests.

Usage: .venv/bin/python research/robustness.py  -> research/results/robustness.md
"""
import copy
import math
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import engine  # noqa: E402
from strategy_tests import START, no_stop_fn, setup, vol_stop_fn  # noqa: E402

from mandate import load_mandate  # noqa: E402
from strategy import compute_features, load_params  # noqa: E402

OUT = HERE / "results"


def kth_day_rule(k):
    cache = {}

    def rule(dates, i):
        key = id(dates)
        if key not in cache:
            s = pd.Series(range(len(dates)), index=dates)
            nth = s.groupby(dates.to_period("M")).cumcount()
            cache[key] = set(np.where(nth.values == k - 1)[0])
        return i in cache[key]
    return rule


def stats(eq, rf):
    r = eq.pct_change().dropna()
    ex = r - rf.reindex(r.index).fillna(0)
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    return {"CAGR": (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1, "Sharpe": ex.mean() / ex.std() * math.sqrt(252),
            "MaxDD": (eq / eq.cummax() - 1).min()}


def main():
    S = setup()
    p0, m0 = load_params("standard"), load_mandate("standard")
    close, volume, rf = S["close"], S["volume"], S["rf"]
    feat = compute_features(close, volume, p0)
    today_cols = [c for c in close.columns if c in S["sectors_today"].index or c in ("SPY", "QQQ")]
    feat_today = compute_features(close[today_cols], volume[today_cols], p0)
    m500 = S["m500"]

    def sp500_only(d):
        k = m500.index.searchsorted(d, side="right") - 1
        return m500.iloc[k]

    def P(**ch):
        p = copy.deepcopy(p0)
        for path, v in ch.items():
            node = p
            *parents, leaf = path.split("__")
            for k in parents:
                node = node[k]
            node[leaf] = v
        return p

    variants = {
        "Agent as-is (today's universe)": dict(feat=feat_today, sectors=S["sectors_today"], member_fn=None),
        "PIT baseline": dict(feat=feat, sectors=S["sectors_all"], member_fn=S["member_fn"]),
        "PIT, no regime filter": dict(feat=feat, sectors=S["sectors_all"], member_fn=S["member_fn"],
                                      params=P(regime__risk_off_invested=0.95)),
        "PIT, no stops": dict(feat=feat, sectors=S["sectors_all"], member_fn=S["member_fn"], stop_fn=no_stop_fn),
        "PIT, vol-scaled stops": dict(feat=feat, sectors=S["sectors_all"], member_fn=S["member_fn"], stop_fn=vol_stop_fn(feat)),
        "PIT, open fills": dict(feat=feat, sectors=S["sectors_all"], member_fn=S["member_fn"], fill="open"),
        "PIT S&P 500 only": dict(feat=feat, sectors=S["sectors_all"], member_fn=sp500_only),
        "PIT S&P 500 only, no regime filter": dict(feat=feat, sectors=S["sectors_all"], member_fn=sp500_only,
                                                   params=P(regime__risk_off_invested=0.95)),
    }
    K = range(1, 11)
    rows, curves = [], {}
    for name, v in variants.items():
        for k in K:
            c, tr, _ = engine.run(v["feat"], v["sectors"], v.get("params", copy.deepcopy(p0)), copy.deepcopy(m0), START,
                                  fill=v.get("fill", "close"), opens=S["opens"], stop_fn=v.get("stop_fn"),
                                  member_fn=v["member_fn"], rebalance_rule=kth_day_rule(k))
            st = stats(c["equity"], rf)
            rows.append({"variant": name, "k": k, **st})
            curves[(name, k)] = c["equity"]
            if k == 1:
                curves[(name, "trades")] = tr
        print(name, "done", file=sys.stderr)
    df = pd.DataFrame(rows)
    base = df[df["variant"] == "PIT baseline"].set_index("k")
    summ = []
    for name, g in df.groupby("variant", sort=False):
        g = g.set_index("k")
        d = g["CAGR"] - base["CAGR"]
        ds = g["Sharpe"] - base["Sharpe"]
        summ.append({"variant": name, "CAGR median": g["CAGR"].median(), "CAGR min": g["CAGR"].min(),
                     "CAGR max": g["CAGR"].max(), "Sharpe median": g["Sharpe"].median(),
                     "Sharpe min": g["Sharpe"].min(), "Sharpe max": g["Sharpe"].max(),
                     "MaxDD median": g["MaxDD"].median(),
                     "beats PIT baseline (CAGR), of 10": int((d > 0).sum()),
                     "beats PIT baseline (Sharpe), of 10": int((ds > 0).sum()),
                     "mean Sharpe diff": ds.mean(), "t(Sharpe diff)": ds.mean() / (ds.std(ddof=1) / math.sqrt(len(ds))) if ds.std() > 0 else np.nan})
    summ = pd.DataFrame(summ).set_index("variant")

    # attribution: P&L by ticker, today's-universe run vs PIT run (k=1)
    tr_t = curves[("Agent as-is (today's universe)", "trades")]
    tr_p = curves[("PIT baseline", "trades")]

    def pnl_by_ticker(tr, feat_close):
        # realized + unrealized at end: buys negative cash, sells positive
        cash = tr.groupby("ticker").apply(lambda g: (-(g["value"] + g["exchange_fee"]) * np.where(g["action"] == "buy", 1, 0)).sum()
                                          + ((-g["value"]) - g["exchange_fee"]).where(g["action"] != "buy", 0).sum())
        held = tr.groupby("ticker")["shares"].sum()
        last = feat_close.iloc[-1].reindex(held.index).fillna(0)
        return cash + held.clip(lower=0) * last

    pt = pnl_by_ticker(tr_t, close).sort_values(ascending=False)
    pp = pnl_by_ticker(tr_p, close)
    pit_ok = {}
    for t in pt.index[:15]:
        # was this ticker in the point-in-time index on its first buy date in the today's-universe run?
        d = tr_t[(tr_t["ticker"] == t) & (tr_t["action"] == "buy")]["date"].min()
        pit_ok[t] = (t in S["member_fn"](d), d.date())
    att = pd.DataFrame({"P&L today's-universe run": pt.head(15), "P&L PIT run": pp.reindex(pt.head(15).index).fillna(0),
                        "first buy (today's run)": [pit_ok[t][1] for t in pt.index[:15]],
                        "in index at that date?": [pit_ok[t][0] for t in pt.index[:15]]})
    removed = [t for t in tr_p["ticker"].unique() if t not in S["sectors_today"].index]
    rem_pnl = pp.reindex(removed).sum()

    lines = ["# Robustness checks", "",
             "## 1. Rebalance-timing luck (10 runs per variant: rebalance on trading day k = 1..10 of each month)",
             "Spread between min and max is noise from timing alone. 't(Sharpe diff)' is a paired t-stat across the 10 "
             "offsets versus the PIT baseline (offsets overlap in time, so treat it as optimistic).", "",
             summ.to_markdown(floatfmt=".3f"), "",
             "## 2. Biggest winners in the agent's backtest, and whether they were really in the index then",
             att.to_markdown(floatfmt=",.0f"), "",
             f"- P&L in the PIT run from {len(removed)} names that have since LEFT the index (absent from the agent's "
             f"backtest): ${rem_pnl:,.0f}",
             f"- Total P&L: today's-universe run ${pt.sum():,.0f}; PIT run ${pp.sum():,.0f}", ""]
    text = "\n".join(lines)
    (OUT / "robustness.md").write_text(text)
    df.to_csv(OUT / "robustness_runs.csv", index=False)
    print(text)


if __name__ == "__main__":
    main()
