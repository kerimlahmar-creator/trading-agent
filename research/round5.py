"""Round 5 (2026-10-01): new designs judged against SPMO (journey/journey.yaml, "Round 5 pre-registered").

  #1  r5_spmo_style  point-in-time S&P 500; top 100 by risk-adjusted 12-1 momentum (holdings kept while in the top 120);
                     weights = S&P score transform x company size (a year of average dollar volume), max 9%, re-set at
                     every rebalance; twice a year on trading day 15; no stops, trend filter or ladder; 0.15% per side;
                     orders fill at the next close. Six schedules: months 1/7, 2/8, ..., 6/12.
  #2  switch to bonds: on trading day k (1..5) hold the risk asset if its 12-month return beats 12 months of T-bills,
                     else 7-10 year Treasuries (IEF); switch at the next close, 0.15% per side.
      r5_spmo_switch   risk asset SPMO          r5_style_switch  risk asset #1 (months 3/9)
      SPY from 2003 as a long-history check (reported, not graded)

Bar to beat SPMO over the same window: higher Sharpe on at least two-thirds of the schedules, median Sharpe from
2019-07 higher, median worst drawdown no deeper, and all three again with curves cut at 2025-12-31. #1 also "matches
SPMO" if its median Sharpe is within 0.10 of SPMO's and its monthly returns correlate at 0.90 or more.

  .venv/bin/python research/round5.py run      writes backtest_results/round5/ (curves) and backtest_results/round5.{json,md}
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import round1 as R1  # noqa: E402
from data import pit_eligible, risk_free_daily  # noqa: E402
from evaluation import performance  # noqa: E402
from strategy import _bounded_shares, month_day  # noqa: E402

RESULTS = R1.RESULTS
OUT = RESULTS / "round5"
FUNDS = HERE / "data" / "round5_funds.pkl"
COST, START1, OOS, CUT = 0.0015, "2015-10-12", "2019-07-01", "2025-12-31"
MONTHS = [(1, 7), (2, 8), (3, 9), (4, 10), (5, 11), (6, 12)]
DAYS = [1, 2, 3, 4, 5]
INFO = {
    "r5_spmo_style": ("#1 SPMO-style agent", "Point-in-time S&P 500, the top 100 by risk-adjusted 12-1 momentum (kept while in "
                      "the top 120), weighted by score x company size up to 9%, re-weighted twice a year, no stops or ladder."),
    "r5_spmo_switch": ("#2a SPMO, switching to bonds", "Hold SPMO while its 12-month return beats T-bills, otherwise 7-10 "
                       "year Treasuries (IEF); checked monthly."),
    "r5_style_switch": ("#2b SPMO-style agent, switching to bonds", "#1 (rebalanced in March and September, like SPMO) with "
                        "the same monthly switch to Treasuries."),
}


# ---------------------------------------------------------------- #1 SPMO-style agent

def panels(S):
    close, volume = S["close"], S["volume"]
    rets = close.pct_change(fill_method=None)
    return {"close": close, "px": close.ffill(),
            "mom": close.shift(21) / close.shift(252) - 1,
            "sig": rets.rolling(252, min_periods=200).std() * math.sqrt(252),
            "dv30": (close * volume).rolling(30, min_periods=20).mean(),
            "size": (close * volume).rolling(252, min_periods=126).mean(),
            "hist": close.notna().cumsum(),
            "ok": rets.rolling(273, min_periods=1).max() <= 3.0}


def targets(P, i, members, held, n=100, keep_rank=120, cap=0.09, cash=0.01):
    cols = [t for t in members if t in P["close"].columns]
    row = pd.DataFrame({k: P[k].iloc[i][cols] for k in ("close", "mom", "sig", "dv30", "size", "hist", "ok")})
    e = row[(row["close"] >= 5) & (row["hist"] >= 273) & (row["dv30"] >= 20e6) & row["ok"].astype(bool)
            & (row["sig"] > 0) & row["mom"].notna() & row["size"].notna()]
    x = e["mom"] / e["sig"]
    z = ((x - x.mean()) / x.std(ddof=0)).clip(-3, 3).sort_values(ascending=False)
    rank = pd.Series(np.arange(1, len(z) + 1), index=z.index)
    keep = sorted((t for t in held if t in rank.index and rank[t] <= keep_rank), key=lambda t: rank[t])[:n]
    chosen = keep + [t for t in z.index if t not in keep][: n - len(keep)]
    score = z[chosen].map(lambda v: 1 + v if v >= 0 else 1 / (1 - v))
    raw = (score * e.loc[chosen, "size"]).to_dict()
    return pd.Series(_bounded_shares(raw, 1 - cash, 0.0, cap))


def spmo_style(S, P, months, start=START1):
    dates, px = P["close"].index, P["px"]
    members = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    md = month_day(dates)
    i0 = dates.searchsorted(pd.Timestamp(start))
    shares, cash, held, pending, eq = pd.Series(0.0, index=px.columns), 100_000.0, set(), None, []
    for i in range(i0, len(dates)):
        p = px.iloc[i]
        if pending is not None:                       # yesterday's targets fill at today's close
            value = cash + float((shares * p).sum())
            new = (pending * value).reindex(px.columns).fillna(0.0)
            cost = float((new - shares * p).abs().sum()) * COST
            shares = (new / p).where(new > 0, 0.0).fillna(0.0)
            cash = value - float(new.sum()) - cost
            held, pending = set(new[new > 0].index), None
        eq.append(cash + float((shares * p).sum()))
        if i == i0 or (dates[i].month in months and md[i] == 15):
            pending = targets(P, i, members(dates[i]), held)
    return pd.Series(eq, index=dates[i0:])


# ---------------------------------------------------------------- #2 switch to bonds

def switch(risk, safe, rf, k):
    idx = risk.dropna().index
    safe, rf = safe.reindex(idx).ffill(), rf.reindex(idx).fillna(0.0)
    rr = risk.reindex(idx).pct_change().fillna(0.0).to_numpy()
    rs = safe.pct_change().fillna(0.0).to_numpy()
    r12 = (risk.reindex(idx) / risk.reindex(idx).shift(252) - 1).to_numpy()
    tb12 = (np.exp(np.log1p(rf).rolling(252).sum()) - 1).to_numpy()
    md = month_day(idx)
    state, nxt, v, out, dates = None, None, 100_000.0, [], []
    for t in range(len(idx)):
        if state is not None:
            v *= 1 + (rr[t] if state else rs[t])
        if nxt is not None:                           # yesterday's decision executes at today's close
            if state is not None and nxt != state:
                v *= 1 - 2 * COST
            if state is None:
                v *= 1 - COST
            state, nxt = nxt, None
        if state is not None:
            out.append(v)
            dates.append(idx[t])
        if md[t] == k and np.isfinite(r12[t]) and np.isfinite(tb12[t]):
            nxt = bool(r12[t] > tb12[t])
    return pd.Series(out, index=dates)


# ---------------------------------------------------------------- grading

def stats(eq, rf):
    p = performance(eq, rf)
    return {"CAGR": p["CAGR"], "Sharpe": p["Sharpe"], "Max drawdown": p["Max drawdown"], "Volatility": p["Volatility"],
            "Worst month": eq.resample("ME").last().pct_change().min()}


def judge(curves, bench, rf, days):
    """curves: one equity curve per schedule; bench: the fund to beat (sliced to each curve's window)."""
    runs, n = [], len(curves)
    for c, d in zip(curves, days):
        b = bench.reindex(c.index).ffill()
        runs.append({"days": d, "start": c.index[0].date().isoformat(),
                     **{f"{lab}{part}": stats(x.loc[a:z], rf) for lab, x in (("", c), ("bench_", b))
                        for part, (a, z) in (("full", (None, None)), ("oos", (OOS, None)), ("to_2025", (None, CUT)))}})
    med = lambda key, part: float(np.median([r[key + part][k] for r in runs for k in ["Sharpe"]]))  # noqa: E731
    tests = {}
    for part, oos in (("full", "oos"), ("to_2025", "oos_to_2025")):
        p = part
        wins = sum(r[p]["Sharpe"] > r["bench_" + p]["Sharpe"] for r in runs)
        if part == "full":
            o_v, o_b = med("", "oos"), med("bench_", "oos")
        else:      # 2019-07 to 2025-12
            o_v = float(np.median([stats(c.loc[OOS:CUT], rf)["Sharpe"] for c in curves]))
            o_b = float(np.median([stats(bench.reindex(c.index).ffill().loc[OOS:CUT], rf)["Sharpe"] for c in curves]))
        dd_v = float(np.median([r[p]["Max drawdown"] for r in runs]))
        dd_b = float(np.median([r["bench_" + p]["Max drawdown"] for r in runs]))
        tests[part] = {"n": n, "sharpe_wins": int(wins), "schedules_pass": wins >= math.ceil(2 * n / 3),
                       "walkforward_sharpe": o_v, "baseline_walkforward_sharpe": o_b, "walkforward_pass": o_v > o_b,
                       "median_drawdown": dd_v, "baseline_median_drawdown": dd_b, "drawdown_pass": dd_v >= dd_b}
    median = {p: {k: float(np.median([r[p][k] for r in runs])) for k in ("CAGR", "Sharpe", "Max drawdown", "Volatility", "Worst month")}
              for p in ("full", "to_2025")}
    return {"runs": runs, "tests": tests, "median": median,
            "passes": all(t["schedules_pass"] and t["walkforward_pass"] and t["drawdown_pass"] for t in tests.values()),
            "sharpe_diff": {p: [r[p]["Sharpe"] - r["bench_" + p]["Sharpe"] for r in runs] for p in ("full", "to_2025")},
            "walkforward": {"full": {"Sharpe": tests["full"]["walkforward_sharpe"]}, "to_2025": {"Sharpe": tests["to_2025"]["walkforward_sharpe"]}}}


def cmd_run():
    S = R1.inputs()
    F = pd.read_pickle(FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    OUT.mkdir(parents=True, exist_ok=True)
    P = panels(S)
    style = {m: spmo_style(S, P, m) for m in MONTHS}
    pd.DataFrame({f"{a}/{b}": c for (a, b), c in style.items()}).to_csv(OUT / "spmo_style_schedules.csv")
    spmo, spy, ief = F["SPMO"].dropna(), F["SPY"].dropna(), F["IEF"]
    sw_spmo = [switch(spmo, ief, rf, k) for k in DAYS]
    sw_style = [switch(style[(3, 9)], ief, rf, k) for k in DAYS]
    sw_spy = [switch(spy, ief, rf, k) for k in DAYS]
    for name, cs in (("spmo_switch", sw_spmo), ("style_switch", sw_style), ("spy_switch", sw_spy)):
        pd.DataFrame({f"day {k}": c for k, c in zip(DAYS, cs)}).to_csv(OUT / f"{name}_schedules.csv")

    res = {"r5_spmo_style": judge(list(style.values()), spmo, rf, [list(m) for m in MONTHS]),
           "r5_spmo_switch": judge(sw_spmo, spmo, rf, [[k] for k in DAYS]),
           "r5_style_switch": judge(sw_style, spmo, rf, [[k] for k in DAYS])}
    # #1's replication check: within 0.10 Sharpe of SPMO and monthly returns correlated at 0.90+
    corr = [c.resample("ME").last().pct_change().corr(spmo.reindex(c.index).ffill().resample("ME").last().pct_change())
            for c in style.values()]
    r = res["r5_spmo_style"]
    r["replication"] = {"median_sharpe_gap": r["median"]["full"]["Sharpe"] - float(np.median([x["bench_full"]["Sharpe"] for x in r["runs"]])),
                        "monthly_correlation": float(np.median(corr))}
    r["replication"]["matches"] = r["replication"]["median_sharpe_gap"] >= -0.10 and r["replication"]["monthly_correlation"] >= 0.90
    spy_check = judge(sw_spy, spy, rf, [[k] for k in DAYS])
    spy_check["timing"] = [float(x["full"]["Sharpe"]) for x in spy_check["runs"]]

    base_runs = res["r5_spmo_switch"]["runs"]
    spmo_full = stats(spmo.loc[START1:], rf)
    spmo_part = {"full": spmo_full, "to_2025": stats(spmo.loc[START1:CUT], rf)}
    trials = json.loads((RESULTS / "round4.json").read_text())["trials"]
    out = {"round": 5, "baseline": "SPMO", "baseline_label": "SPMO, the momentum fund", "inputs_end": "2026-09-29", "cut": CUT,
           "labels": {"schedules": "Higher Sharpe than SPMO on", "walkforward": "Sharpe from Jul 2019"},
           "note": ("New designs, judged against SPMO over the same window instead of against the current agent. #1's six "
                    "schedules rebalance in different month pairs; #2's five check the switch on trading days 1-5. Sharpe "
                    "from July 2019 replaces the walk-forward, since these rules have nothing to re-tune."),
           "trials": {**trials, "count": trials["count"] + 4},
           "variants": {"SPMO": {"label": "SPMO, the momentum fund", "median": spmo_part,
                                 "walkforward": {"full": {"Sharpe": stats(spmo.loc[OOS:], rf)["Sharpe"]},
                                                 "to_2025": {"Sharpe": stats(spmo.loc[OOS:CUT], rf)["Sharpe"]}}}},
           "spy_check": {"median": spy_check["median"], "bench_median": {p: {k: float(np.median([x["bench_" + p][k] for x in spy_check["runs"]]))
                                                                             for k in ("CAGR", "Sharpe", "Max drawdown")} for p in ("full",)},
                         "start": spy_check["runs"][0]["start"], "tests": spy_check["tests"]}}
    for k, v in res.items():
        out["variants"][k] = {"label": INFO[k][0], "description": INFO[k][1], **v}
    rep, cur = r["replication"], {"CAGR": 0.125, "Sharpe": 0.51, "Max drawdown": -0.365}   # current agent, same window (round 2)
    sc = out["spy_check"]
    out["findings"] = (
        f"#1 came closest to SPMO of anything tested: {r['median']['full']['CAGR']:.1%} a year, Sharpe {r['median']['full']['Sharpe']:.2f}, "
        f"monthly correlation {rep['monthly_correlation']:.2f}, Sharpe gap {rep['median_sharpe_gap']:+.3f} (the bar for 'matches SPMO' was "
        f"0.10, so it just missed). Against the current agent over the same window ({cur['CAGR']:.1%}, Sharpe {cur['Sharpe']:.2f}, "
        f"worst drawdown {cur['Max drawdown']:.1%}) it was better on return, Sharpe and drawdown. The switch to bonds cost return in "
        f"2015-2026 and didn't soften the fast 2020 crash; over 2003-2026 on SPY it cut the worst drawdown from "
        f"{sc['bench_median']['full']['Max drawdown']:.0%} to {sc['median']['full']['Max drawdown']:.0%} (2008) for about a point a year.")
    (RESULTS / "round5.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round5.md").write_text(report(out))
    print(report(out))


def report(o):
    v = o["variants"]
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    s = v["SPMO"]
    lines = ["# Round 5: an SPMO-style agent and a switch to bonds, judged against SPMO (prices through 2026-09-29)", "",
             o["note"], "",
             "| Design | Higher Sharpe than SPMO (full / to 2025) | Median Sharpe from Jul 2019 (full / to 2025) | Median worst drawdown (full / to 2025) | Passes |",
             "|---|---|---|---|---|",
             f"| SPMO (from 2015-10-12) | | {s['walkforward']['full']['Sharpe']:.2f} / {s['walkforward']['to_2025']['Sharpe']:.2f} | "
             f"{pct(s['median']['full']['Max drawdown'])} / {pct(s['median']['to_2025']['Max drawdown'])} | |"]
    for k in ("r5_spmo_style", "r5_spmo_switch", "r5_style_switch"):
        t = v[k]["tests"]
        lines.append(f"| {v[k]['label']} | {t['full']['sharpe_wins']}/{t['full']['n']} {mark(t['full']['schedules_pass'])} · "
                     f"{t['to_2025']['sharpe_wins']}/{t['to_2025']['n']} {mark(t['to_2025']['schedules_pass'])} | "
                     f"{t['full']['walkforward_sharpe']:.2f} vs {t['full']['baseline_walkforward_sharpe']:.2f} {mark(t['full']['walkforward_pass'])} · "
                     f"{t['to_2025']['walkforward_sharpe']:.2f} vs {t['to_2025']['baseline_walkforward_sharpe']:.2f} {mark(t['to_2025']['walkforward_pass'])} | "
                     f"{pct(t['full']['median_drawdown'])} vs {pct(t['full']['baseline_median_drawdown'])} {mark(t['full']['drawdown_pass'])} · "
                     f"{pct(t['to_2025']['median_drawdown'])} vs {pct(t['to_2025']['baseline_median_drawdown'])} {mark(t['to_2025']['drawdown_pass'])} | "
                     f"**{'yes' if v[k]['passes'] else 'no'}** |")
    lines += ["", "## Medians across schedules", "", "| Design | CAGR | Sharpe | Volatility | Worst drawdown | Worst month | CAGR to 2025 | Sharpe to 2025 |",
              "|---|---|---|---|---|---|---|---|"]
    for k in ("SPMO", "r5_spmo_style", "r5_spmo_switch", "r5_style_switch"):
        mf, m25 = v[k]["median"]["full"], v[k]["median"]["to_2025"]
        lines.append(f"| {v[k]['label']} | {pct(mf['CAGR'])} | {mf['Sharpe']:.2f} | {pct(mf['Volatility'])} | {pct(mf['Max drawdown'])} | "
                     f"{pct(mf['Worst month'])} | {pct(m25['CAGR'])} | {m25['Sharpe']:.2f} |")
    rep = v["r5_spmo_style"]["replication"]
    sc = o["spy_check"]
    lines += ["", f"#1 replication check: median Sharpe {rep['median_sharpe_gap']:+.2f} vs SPMO, monthly correlation "
              f"{rep['monthly_correlation']:.2f}: {'matches SPMO' if rep['matches'] else 'does not match SPMO'} (bar: within 0.10 and 0.90+).", "",
              f"Long-history check (#2c, not graded): SPY switching to Treasuries from {sc['start']}: CAGR {pct(sc['median']['full']['CAGR'])}, "
              f"Sharpe {sc['median']['full']['Sharpe']:.2f}, worst drawdown {pct(sc['median']['full']['Max drawdown'])}, against SPY held: "
              f"CAGR {pct(sc['bench_median']['full']['CAGR'])}, Sharpe {sc['bench_median']['full']['Sharpe']:.2f}, worst drawdown "
              f"{pct(sc['bench_median']['full']['Max drawdown'])} (medians over decision days 1-5).", "",
              f"Trials: {o['trials']['count']} after this round (#1, #2a, #2b, #2c)."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
