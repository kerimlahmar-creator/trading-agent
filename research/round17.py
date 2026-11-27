"""Round 17 (2026-10-02, nightly lab, extra run): return seasonality among momentum winners (journey/journey.yaml,
"Round 17 pre-registered").

On trading day k (1..5) of month m: round 12's eligible point-in-time S&P 500 members, top 200 by risk-adjusted 12-1
momentum, hold the 100 with the highest average calendar-month-m return over the previous 5 years (>= 2 years needed,
otherwise left out). Equal weight, round 12's construction. Comparison: round 12's top 100 by risk-adjusted momentum.
  Gate 2003-01..2013-05: median Sharpe >= comparison + 0.05, median worst drawdown no deeper, median Sharpe gain > 0
  in 2003-2007 and 2008-2013-05.
  Window 2015-10-13..2026-09-29, only if the gate passes: vs SPMO, round 12's bar.
Same-night bug fix (logged): the first run crashed on an empty pick (too little history in 2002-01/2003). A pick is now
made only when 100 names have a score, and both portfolios are compared from the seasonal one's first day (2003-02).

  .venv/bin/python research/round17.py run
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import round1 as R1  # noqa: E402
import round5 as R5  # noqa: E402
import round12 as R12  # noqa: E402
from data import pit_eligible, risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
N, POOL = R12.N, R12.POOL
GATE, HALVES, WINDOW = R12.GATE, R12.HALVES, R12.WINDOW


def seasonal(close, years=5, min_years=2):
    """Daily panel: for a day in month m of year y, the mean month-m return over years y-1..y-years."""
    mret = close.resample("ME").last().pct_change(fill_method=None)
    lags = [mret.shift(12 * j) for j in range(1, years + 1)]
    total = sum(x.fillna(0.0) for x in lags)
    count = sum(x.notna().astype(int) for x in lags)
    seas = (total / count).where(count >= min_years)            # row = month m, built only from earlier years
    seas.index = seas.index.to_period("M")
    return seas.reindex(close.index.to_period("M")).set_axis(close.index)


def pick_seas(row):
    pool = row.loc[(row["mom"] / row["sig"]).sort_values(ascending=False).index[:POOL]]
    return list(pool["seas"].dropna().sort_values(ascending=False).index[:N])


def pick_plain(row):
    return list((row["mom"] / row["sig"]).sort_values(ascending=False).index[:N])


RULES = {"seas": pick_seas, "plain": pick_plain}


def picks(P, members, k, rule):
    close = P["close"]
    md = month_day(close.index)
    out = {}
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist", "seas")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) >= POOL:
            sel = rule(row)
            if len(sel) == N:                         # bug fix 2026-10-02: no pick until 100 names have a score
                out[d] = sel
    return out


def run_rules(close, members, span):
    P = R12.panels(close)
    P["seas"] = seasonal(close)
    res = {}
    for name, rule in RULES.items():
        res[name] = []
        for k in R5.DAYS:
            r, tr = R12.simulate(close, picks(P, members, k, rule))
            res[name].append((k, r.loc[span[0]:span[1]], tr.loc[span[0]:span[1]]))
    # both portfolios start on the first day the seasonal one holds stocks (Feb 2003 in the gate: Jan 2001 has no return)
    for j, k in enumerate(R5.DAYS):
        start = max(res["seas"][j][1].index[0], res["plain"][j][1].index[0])
        for name in res:
            kk, r, tr = res[name][j]
            res[name][j] = (kk, r.loc[start:], tr.loc[start:])
    return res


def gate(close, members, rf):
    res = run_rules(close, members, GATE)
    grow = R12.grow
    rows = []
    for (k, rs, ts), (_, rp, tp) in zip(res["seas"], res["plain"]):
        yrs = len(rs) / 252
        row = {"k": k, "seas": R5.stats(grow(rs), rf), "plain": R5.stats(grow(rp), rf),
               "turnover_seas": float(ts.sum() / 2 / yrs), "turnover_plain": float(tp.sum() / 2 / yrs), "corr": float(rs.corr(rp)),
               "year_gap": {str(y): float((1 + rs[rs.index.year == y]).prod() - (1 + rp[rp.index.year == y]).prod()) for y in sorted(set(rs.index.year))}}
        for j, (a, z) in enumerate(HALVES):
            row[f"half{j + 1}"] = {"seas": R5.stats(grow(rs.loc[a:z]), rf)["Sharpe"], "plain": R5.stats(grow(rp.loc[a:z]), rf)["Sharpe"]}
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in ("seas", "plain")}
    half_gain = [float(np.median([r[f"half{j + 1}"]["seas"] - r[f"half{j + 1}"]["plain"] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["seas"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["seas"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    years = sorted(rows[0]["year_gap"])
    return {"span": list(GATE), "median": med, "half_gain": half_gain, "runs": rows, "checks": checks,
            "passes": all(checks.values()), "wins": int(sum(r["seas"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover_seas": float(np.median([r["turnover_seas"] for r in rows])),
            "turnover_plain": float(np.median([r["turnover_plain"] for r in rows])),
            "corr": float(np.median([r["corr"] for r in rows])),
            "median_year_gap": {y: float(np.median([r["year_gap"][y] for r in rows])) for y in years}}


def window(S, F, rf):
    members = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    spmo = F["SPMO"].dropna()
    res = run_rules(S["close"], members, WINDOW)
    seas = [R12.grow(r) for _, r, _ in res["seas"]]
    plain = [R12.grow(r) for _, r, _ in res["plain"]]
    j = R5.judge(seas, spmo, rf, [[k] for k in R5.DAYS])
    jp = R5.judge(plain, spmo, rf, [[k] for k in R5.DAYS])
    gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
    checks = {f"{p}_{c}": ok for p in ("full", "to_2025") for c, ok in
              (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
    return {"median": j["median"], "plain_median": jp["median"], "gap": gap, "tests": j["tests"], "checks": checks,
            "passes": all(checks.values()), "spmo": R5.stats(spmo.loc[WINDOW[0]:WINDOW[1]], rf),
            "corr_seas_plain": float(np.median([a.corr(b) for (_, a, _), (_, b, _) in zip(res["seas"], res["plain"])])),
            "seas_runs": [{"k": k, **R5.stats(R12.grow(r), rf)} for k, r, _ in res["seas"]]}


def cmd_run():
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    S = R1.inputs()
    G = pd.read_pickle(D / "round11_gate_prices.pkl")
    g = gate(G["close"], S["by_index"]["sp500"].members_on, rf)
    out = {"round": 17, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window(S, F, rf)
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round17.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round17.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 17: momentum winners that also do well in this calendar month", "",
             f"## Gate, 2003-01 to 2013-05: {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("seas", "Top 200 by momentum, the 100 best in this calendar month"), ("plain", "Top 100 by risk-adjusted momentum")):
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2003-2007 "
              f"{g['half_gain'][0]:+.2f}, 2008-2013 {g['half_gain'][1]:+.2f}",
              f"- One-way turnover a year: {pct(g['turnover_seas'])} vs {pct(g['turnover_plain'])}; daily return correlation {g['corr']:.2f}",
              "- Yearly return gap vs the comparison (median): " + ", ".join(f"{y} {v:+.1%}" for y, v in g["median_year_gap"].items()),
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("Seasonal momentum (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules; correlation with the plain top 100 {w['corr_seas_plain']:.2f}",
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
