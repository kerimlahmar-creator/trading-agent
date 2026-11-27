"""Compare strategy variants on the DEVELOPMENT period only.

The holdout period (2022 onward) stays untouched until one variant is chosen,
so the final test isn't contaminated by tuning. Every variant run counts as a trial for
the deflated Sharpe ratio: add them to `trials` in journey/journey.yaml.

Universe is point-in-time by default (see backtest.py); --universe today reproduces the
original (biased) comparison.

Usage: python compare_variants.py [--universe pit|today]
"""
import argparse
import copy

import pandas as pd

from backtest import run, stats
from data import load_benchmarks, risk_free_daily
from strategy import load_params

DEV_START, DEV_END = "2015-01-01", "2021-12-31"


def variant(**changes):
    p = copy.deepcopy(load_params("standard"))   # the original v1 comparison, on the Standard rules
    for path, value in changes.items():
        node = p
        *parents, leaf = path.split("__")
        for k in parents:
            node = node[k]
        node[leaf] = value
    return p


VARIANTS = {
    "A: risk-adj + low-vol, inv-vol wts": variant(
        signals__risk_adjust_long=True,
        signals__weights={"long_momentum": 0.5, "mid_momentum": 0.3, "low_volatility": 0.2},
        selection__weighting="inverse_vol"),
    "B: risk-adj, no low-vol, equal wts": variant(
        signals__risk_adjust_long=True,
        signals__weights={"long_momentum": 0.6, "mid_momentum": 0.4, "low_volatility": 0.0},
        selection__weighting="equal"),
    "C: raw momentum, equal wts": variant(
        signals__risk_adjust_long=False,
        signals__weights={"long_momentum": 0.6, "mid_momentum": 0.4, "low_volatility": 0.0},
        selection__weighting="equal"),
    "D: C without regime filter": variant(
        signals__risk_adjust_long=False,
        signals__weights={"long_momentum": 0.6, "mid_momentum": 0.4, "low_volatility": 0.0},
        selection__weighting="equal",
        regime__risk_off_invested=0.95),
}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--universe", choices=["pit", "today"], default="pit")
    universe = ap.parse_args().universe
    bench = load_benchmarks()
    rows = {}
    for name, params in VARIANTS.items():
        curve, trades, state, close = run(DEV_START, DEV_END, params=params, universe=universe, mode="standard")
        rf = risk_free_daily(bench, curve.index)
        s = stats(curve["equity"], rf)
        spy = bench["SPY"].reindex(curve.index)
        roll = (curve["equity"].pct_change(252) - spy.pct_change(252)).dropna()
        s["Beat SPY 12m by 5+"] = (roll >= 0.05).mean()
        s["Avg invested"] = curve["invested"].mean()
        s["Trades/yr"] = len(trades) / 7
        rows[name] = s
    for b in ("SPY", "QQQ", "RSP", "MTUM"):
        rows[b] = stats(bench[b].reindex(curve.index), rf)
    df = pd.DataFrame(rows).T
    fmt = {c: "{:.1%}" for c in df.columns}
    fmt["Sharpe"] = fmt["Trades/yr"] = "{:.2f}"
    print(f"Development period {DEV_START} to {DEV_END} ({universe} universe; Sharpe = excess over T-bills)\n")
    print(df.apply(lambda col: col.map(lambda v: "" if pd.isna(v) else fmt[col.name].format(v))).to_markdown())
