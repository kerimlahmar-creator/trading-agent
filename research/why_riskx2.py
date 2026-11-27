"""Why did Risk x2 beat Standard? Attribution by switching each Risk x2 change on (in Standard) and off
(in Risk x2), one group at a time, across 10 rebalance days, plus mechanism checks:

  1. return by rank bucket (does the top 20 earn more than ranks 21-40?)
  2. exits: how often each mode sells, why, and what the sold stocks did next
  3. exposure: average invested, beta and alpha vs SPY
  4. which years and which stocks made the difference; how concentrated in one sector each mode ran

Usage: .venv/bin/python research/why_riskx2.py  -> research/results/why_riskx2.md (+ .json)
"""
import copy
import json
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
from robustness import kth_day_rule  # noqa: E402
from stats_utils import nw_tstat, ols  # noqa: E402

import modes as risk_modes  # noqa: E402
from data import load_backtest_data, load_benchmarks, risk_free_daily  # noqa: E402
from evaluation import performance  # noqa: E402
from mandate import load_mandate  # noqa: E402
from strategy import compute_features, excluded_tickers, load_params, rank  # noqa: E402

OUT = HERE / "results"
K = range(1, 11)


def groups():
    x2 = risk_modes.mode_info("riskx2")
    m, s = x2["mandate"], x2["strategy"]
    return {
        "Fewer, bigger positions": ({"portfolio": {"positions": m["portfolio"]["positions"],
                                                   "position_size": m["portfolio"]["position_size"]},
                                     "execution": m["execution"]}, {"selection": s["selection"]}),
        "Wider stops": ({"risk": {"position_stop_loss": m["risk"]["position_stop_loss"],
                                  "position_trailing_stop": m["risk"]["position_trailing_stop"]}}, {}),
        "Doubled drawdown ladder": ({"risk": {"max_drawdown_hard": m["risk"]["max_drawdown_hard"],
                                              "drawdown_ladder": m["risk"]["drawdown_ladder"]}}, {}),
        "Softer regime cut (80%)": ({}, {"regime": s["regime"]}),
        "Looser sector / correlation caps": ({"portfolio": {"sector": m["portfolio"]["sector"],
                                                            "correlation": m["portfolio"]["correlation"]}}, {}),
    }


def run_all(feat, sectors, mem, bench, configs):
    rows, keep = [], {}
    for name, (m, p) in configs.items():
        for k in K:
            c, tr, _ = engine.run(feat, sectors, copy.deepcopy(p), copy.deepcopy(m), "2015-01-01",
                                  member_fn=mem.members_on, rebalance_rule=kth_day_rule(k))
            eq = c["equity"]
            perf = performance(eq, risk_free_daily(bench, eq.index))
            rows.append({"config": name, "k": k, **perf, "invested": c["invested"].mean(), "positions": c["positions"].mean()})
            if k == 1:
                keep[name] = (c, tr)
        print(f"  {name}", file=sys.stderr)
    return pd.DataFrame(rows), keep


def summarize(df, base_name):
    base = df[df["config"] == base_name].set_index("k")
    out = []
    for name, g in df.groupby("config", sort=False):
        g = g.set_index("k")
        dc, ds = g["CAGR"] - base["CAGR"], g["Sharpe"] - base["Sharpe"]
        out.append({"config": name, "CAGR": g["CAGR"].median(), "Sharpe": g["Sharpe"].median(),
                    "MaxDD": g["Max drawdown"].median(), "Vol": g["Volatility"].median(),
                    "Invested": g["invested"].median(), "Positions": g["positions"].median(),
                    "dCAGR vs base": dc.mean(), "CAGR up (of 10)": int((dc > 0).sum()),
                    "dSharpe vs base": ds.mean(), "Sharpe up (of 10)": int((ds > 0).sum())})
    return pd.DataFrame(out).set_index("config")


def rank_buckets(feat, sectors, mem, params, mandate, close):
    """Next-month return of rank buckets (agent's composite, its filters, point-in-time members) minus the
    equal-weight average of all eligible stocks."""
    me = pd.DatetimeIndex(close.index.to_series().groupby(close.index.to_period("M")).last().values)
    me = me[me >= "2015-01-01"]
    buckets = [(1, 10), (11, 20), (21, 40), (41, 75)]
    rows = []
    for a, b in zip(me[:-1], me[1:]):
        i = close.index.get_loc(a)
        r = rank(feat, i, sectors, params, mandate, exclude=list(excluded_tickers(mandate, a)), universe=mem.members_on(a))
        if len(r) < 100:
            continue
        fwd = (close.loc[b, r.index] / close.loc[a, r.index] - 1)
        ew = fwd.mean()
        row = {"date": b}
        for lo, hi in buckets:
            sel = r.index[(r["rank"] >= lo) & (r["rank"] <= hi)]
            row[f"{lo}-{hi}"] = fwd[sel].mean() - ew
        rows.append(row)
    df = pd.DataFrame(rows).set_index("date")
    out = {}
    for lab, part in (("2015-2026", df), ("2015-2021", df.loc[:"2021"]), ("2022-2026", df.loc["2022":])):
        out[lab] = {c: (part[c].mean() * 100, nw_tstat(part[c])) for c in df.columns}
    diff = df["1-10"].add(df["11-20"]).div(2) - df["21-40"]
    out["top20_minus_21_40"] = (diff.mean() * 100, nw_tstat(diff))
    return out


def exits(trades, close, ew):
    s = trades[trades["action"] == "sell"].copy()
    s["kind"] = s["reason"].str.split(":").str[0]
    rows = []
    for _, e in s.iterrows():
        i = close.index.get_loc(e["date"])
        j = min(i + 63, len(close) - 1)
        if j - i < 20 or e["date"] not in ew.index:
            continue
        rows.append({"kind": e["kind"], "after": close[e["ticker"]].iloc[j] / close[e["ticker"]].iloc[i] - 1
                     - (ew.iloc[ew.index.get_loc(close.index[j])] / ew.loc[e["date"]] - 1), "pnl": e["realized_pnl"]})
    d = pd.DataFrame(rows)
    years = (close.index[-1] - pd.Timestamp("2015-01-02")).days / 365.25
    g = d.groupby("kind").agg(per_year=("after", lambda x: len(x) / years), next_3m_vs_universe=("after", "mean"),
                              realized_pnl=("pnl", "sum"))
    return g


def holdings_by_month(trades, close, sectors, curve):
    """Rebuild month-end holdings from the trade log; return the top-sector weight and P&L by ticker."""
    t = trades.copy()
    t["signed"] = np.where(t["action"] == "buy", t["shares"], t["shares"])  # sells are logged negative
    shares = t.pivot_table(index="date", columns="ticker", values="signed", aggfunc="sum").fillna(0).cumsum()
    shares = shares.reindex(close.index).ffill().fillna(0).loc["2015-01-01":]
    me = shares.resample("ME").last().index
    top = []
    for d in me:
        dd = shares.index[shares.index <= d][-1]
        val = shares.loc[dd] * close.loc[dd, shares.columns].fillna(0)
        val = val[val > 1]
        eq = curve["equity"].loc[:dd].iloc[-1]
        if len(val):
            by = val.groupby(sectors.reindex(val.index).fillna("?")).sum() / eq
            top.append({"date": d, "top_sector": by.idxmax(), "top_weight": by.max()})
    return pd.DataFrame(top).set_index("date")


def pnl_by_ticker(trades, close):
    cash = (-trades["value"] - trades["exchange_fee"]).groupby(trades["ticker"]).sum()
    held = trades.groupby("ticker")["shares"].sum()
    last = close.iloc[-1].reindex(held.index).fillna(0)
    return (cash + held.clip(lower=0) * last).sort_values(ascending=False)


def main():
    OUT.mkdir(exist_ok=True)
    close, volume, sectors, mem = load_backtest_data()
    bench = load_benchmarks()
    pS, mS = load_params("standard"), load_mandate("standard")
    pX, mX = load_params("riskx2"), load_mandate("riskx2")
    feat = compute_features(close, volume, pS)   # signals and filters are identical in both modes

    G = groups()
    on = {"Standard": (mS, pS)}
    for g, (dm, dp) in G.items():
        on[f"Standard + {g}"] = (risk_modes.merge(mS, dm), risk_modes.merge(pS, dp))
    off = {"Risk x2": (mX, pX)}
    for g, (dm, dp) in G.items():
        # put the Standard values back for this group only
        std_m = {k: v for k, v in mS.items()}
        undo_m = {sec: ({kk: mS[sec][kk] for kk in vals} if isinstance(vals, dict) else mS[sec]) for sec, vals in dm.items()}
        undo_p = {sec: ({kk: pS[sec][kk] for kk in vals} if isinstance(vals, dict) else pS[sec]) for sec, vals in dp.items()}
        off[f"Risk x2 without {g}"] = (risk_modes.merge(mX, undo_m), risk_modes.merge(pX, undo_p))
    print("one change on, in Standard:", file=sys.stderr)
    df_on, keep_on = run_all(feat, sectors, mem, bench, on)
    print("one change off, in Risk x2:", file=sys.stderr)
    df_off, keep_off = run_all(feat, sectors, mem, bench, off)
    s_on, s_off = summarize(df_on, "Standard"), summarize(df_off, "Risk x2")

    # mechanisms
    rb = rank_buckets(feat, sectors, mem, pS, mS, close)
    sys.path.insert(0, str(HERE))
    from strategy_tests import ew_index  # noqa: E402
    ew = ew_index(close, mem.members_on, "2015-01-01")
    cS, tS = keep_on["Standard"]
    cX, tX = keep_off["Risk x2"]
    ex = {"Standard": exits(tS, close, ew), "Risk x2": exits(tX, close, ew)}
    spy = bench["SPY"]
    rf = risk_free_daily(bench, close.index)
    expo = {}
    for name, c in (("Standard", cS), ("Risk x2", cX)):
        me = c["equity"].resample("ME").last().pct_change().dropna()
        ms = spy.reindex(c.index).resample("ME").last().pct_change().reindex(me.index)
        mrf = rf.reindex(c.index).resample("ME").sum().reindex(me.index)
        b, t, _ = ols((me - mrf).values, (ms - mrf).values)
        expo[name] = {"invested": c["invested"].mean(), "below_70pct_invested": (c["invested"] < 0.70).mean(),
                      "beta": b[1], "alpha_pct_yr": b[0] * 1200, "t_alpha": t[0]}
    yr = pd.DataFrame({n: c["equity"].resample("YE").last().pct_change() for n, c in (("Standard", cS), ("Risk x2", cX))})
    yr.iloc[0] = [c["equity"].loc[:"2015"].iloc[-1] / c["equity"].iloc[0] - 1 for c in (cS, cX)]
    yr.index = yr.index.year
    yr["Risk x2 - Standard"] = yr["Risk x2"] - yr["Standard"]
    ex_big = [y for y in (2024, 2026) if y in yr.index]
    def cagr_excl(c, years):
        r = c["equity"].pct_change().dropna()
        r = r[~r.index.year.isin(years)]
        n = len(r) / 252
        return (1 + r).prod() ** (1 / n) - 1
    pS_t, pX_t = pnl_by_ticker(tS, close), pnl_by_ticker(tX, close)
    secS, secX = holdings_by_month(tS, close, sectors, cS), holdings_by_month(tX, close, sectors, cX)

    fmt_tab = lambda t: t.to_markdown(floatfmt=".3f")  # noqa: E731
    lines = ["# Why did Risk x2 beat Standard?", "",
             "Point-in-time universe, 2015-01 to 2026-09. Medians over 10 rebalance days; 'up (of 10)' counts the "
             "rebalance days on which the change improved the result versus its base.", "",
             "## A. Turn ONE Risk x2 change on, inside Standard", fmt_tab(s_on), "",
             "## B. Turn ONE Risk x2 change off, inside Risk x2", fmt_tab(s_off), "",
             "## C. Return by rank bucket (next month, minus the equal-weight eligible average, %/month, NW t)"]
    for lab in ("2015-2026", "2015-2021", "2022-2026"):
        lines.append(f"- {lab}: " + "; ".join(f"ranks {c}: {v[0]:+.2f} (t={v[1]:.2f})" for c, v in rb[lab].items()))
    lines += [f"- Top 20 minus ranks 21-40: {rb['top20_minus_21_40'][0]:+.2f}%/month (t={rb['top20_minus_21_40'][1]:.2f})", "",
              "## D. Exits (rebalance day 1 runs)"]
    for n, g in ex.items():
        lines += [f"### {n}", g.to_markdown(floatfmt=".3f"), ""]
    lines += ["## E. Exposure", pd.DataFrame(expo).T.to_markdown(floatfmt=".3f"), "",
              "## F. Calendar years", yr.map(lambda v: f"{v:+.1%}").to_markdown(), "",
              f"- CAGR excluding {ex_big}: Standard {cagr_excl(cS, ex_big):.1%}, Risk x2 {cagr_excl(cX, ex_big):.1%}", "",
              "## G. Biggest contributors (P&L on $100k, rebalance day 1)",
              pd.DataFrame({"Standard": pS_t.head(10).round(0).index + " " + pS_t.head(10).round(0).astype(int).astype(str),
                            "Risk x2": pX_t.head(10).round(0).index + " " + pX_t.head(10).round(0).astype(int).astype(str)}).to_markdown(index=False), "",
              f"- Top-10 names' share of total P&L: Standard {pS_t.head(10).sum() / pS_t.sum():.0%}, Risk x2 {pX_t.head(10).sum() / pX_t.sum():.0%}",
              f"- Average weight of the largest sector: Standard {secS['top_weight'].mean():.0%}, Risk x2 {secX['top_weight'].mean():.0%}; "
              f"months with >40% in one sector: Standard {(secS['top_weight'] > 0.40).mean():.0%}, Risk x2 {(secX['top_weight'] > 0.40).mean():.0%}"]
    text = "\n".join(lines)
    (OUT / "why_riskx2.md").write_text(text)
    (OUT / "why_riskx2.json").write_text(json.dumps({"on": s_on.reset_index().to_dict("records"),
                                                     "off": s_off.reset_index().to_dict("records")}, default=float, indent=1))
    print(text)


if __name__ == "__main__":
    main()
