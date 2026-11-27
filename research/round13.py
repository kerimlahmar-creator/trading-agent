"""Round 13 (2026-10-02, nightly lab): 52-week-high momentum (journey/journey.yaml, "Round 13 pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members with round 12's filters (close >= $5, >= 273 days
of history, 12-1 momentum and volatility available), score = close / highest close of the last 252 days, hold the top
100 (ties broken by risk-adjusted 12-1 momentum), equal weight. Round 12's construction (next close, drifting weights,
0.15% per side). Comparison: round 12's top 100 by risk-adjusted 12-1 momentum.
  Gate 2003-01..2013-05: median Sharpe >= comparison + 0.05, median worst drawdown no deeper, median Sharpe gain > 0
  in 2003-2007 and 2008-2013-05.
  Window 2015-10-13..2026-09-29, only if the gate passes: vs SPMO, round 12's bar.

  .venv/bin/python research/round13.py run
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
N = R12.N
GATE, HALVES, WINDOW = R12.GATE, R12.HALVES, R12.WINDOW


def pick_high(row):
    ra = (row["mom"] / row["sig"]).to_numpy()
    order = np.lexsort((-ra, -row["near"].to_numpy()))       # primary: nearness to the high; ties: risk-adjusted momentum
    return list(row.index[order[:N]])


def pick_plain(row):
    return list((row["mom"] / row["sig"]).sort_values(ascending=False).index[:N])


RULES = {"high": pick_high, "plain": pick_plain}


def picks(P, members, k, rule):
    close = P["close"]
    md = month_day(close.index)
    out = {}
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist", "near")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0) & row["near"].notna()]
        if len(row) >= R12.POOL:
            out[d] = rule(row)
    return out


def run_rules(close, members, span):
    P = R12.panels(close)
    P["near"] = close / close.rolling(252, min_periods=252).max()
    res = {}
    for name, rule in RULES.items():
        res[name] = []
        for k in R5.DAYS:
            r, tr = R12.simulate(close, picks(P, members, k, rule))
            res[name].append((k, r.loc[span[0]:span[1]], tr.loc[span[0]:span[1]]))
    return res


def gate(close, members, rf):
    res = run_rules(close, members, GATE)
    grow = R12.grow
    rows = []
    for (k, rh, th), (_, rp, tp) in zip(res["high"], res["plain"]):
        yrs = len(rh) / 252
        row = {"k": k, "high": R5.stats(grow(rh), rf), "plain": R5.stats(grow(rp), rf),
               "turnover_high": float(th.sum() / 2 / yrs), "turnover_plain": float(tp.sum() / 2 / yrs), "corr": float(rh.corr(rp)),
               "year_gap": {str(y): float((1 + rh[rh.index.year == y]).prod() - (1 + rp[rp.index.year == y]).prod()) for y in sorted(set(rh.index.year))}}
        for j, (a, z) in enumerate(HALVES):
            row[f"half{j + 1}"] = {"high": R5.stats(grow(rh.loc[a:z]), rf)["Sharpe"], "plain": R5.stats(grow(rp.loc[a:z]), rf)["Sharpe"]}
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in ("high", "plain")}
    half_gain = [float(np.median([r[f"half{j + 1}"]["high"] - r[f"half{j + 1}"]["plain"] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["high"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["high"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    years = sorted(rows[0]["year_gap"])
    return {"span": list(GATE), "median": med, "half_gain": half_gain, "runs": rows, "checks": checks,
            "passes": all(checks.values()), "wins": int(sum(r["high"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover_high": float(np.median([r["turnover_high"] for r in rows])),
            "turnover_plain": float(np.median([r["turnover_plain"] for r in rows])),
            "corr": float(np.median([r["corr"] for r in rows])),
            "median_year_gap": {y: float(np.median([r["year_gap"][y] for r in rows])) for y in years}}


def window(S, F, rf):
    members = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    spmo = F["SPMO"].dropna()
    res = run_rules(S["close"], members, WINDOW)
    high = [R12.grow(r) for _, r, _ in res["high"]]
    plain = [R12.grow(r) for _, r, _ in res["plain"]]
    j = R5.judge(high, spmo, rf, [[k] for k in R5.DAYS])
    jp = R5.judge(plain, spmo, rf, [[k] for k in R5.DAYS])
    gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
    checks = {f"{p}_{c}": ok for p in ("full", "to_2025") for c, ok in
              (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
    return {"median": j["median"], "plain_median": jp["median"], "gap": gap, "tests": j["tests"], "checks": checks,
            "passes": all(checks.values()), "spmo": R5.stats(spmo.loc[WINDOW[0]:WINDOW[1]], rf),
            "corr_high_plain": float(np.median([a.corr(b) for (_, a, _), (_, b, _) in zip(res["high"], res["plain"])])),
            "high_runs": [{"k": k, **R5.stats(R12.grow(r), rf)} for k, r, _ in res["high"]]}


def cmd_run():
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    S = R1.inputs()
    G = pd.read_pickle(D / "round11_gate_prices.pkl")
    g = gate(G["close"], S["by_index"]["sp500"].members_on, rf)
    out = {"round": 13, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window(S, F, rf)
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round13.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round13.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 13: 52-week-high momentum (stocks closest to their yearly high)", "",
             f"## Gate, 2003-01 to 2013-05: {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("high", "100 closest to their 52-week high"), ("plain", "Top 100 by risk-adjusted momentum")):
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2003-2007 "
              f"{g['half_gain'][0]:+.2f}, 2008-2013 {g['half_gain'][1]:+.2f}",
              f"- One-way turnover a year: {pct(g['turnover_high'])} vs {pct(g['turnover_plain'])}; daily return correlation {g['corr']:.2f}",
              "- Yearly return gap vs the comparison (median): " + ", ".join(f"{y} {v:+.1%}" for y, v in g["median_year_gap"].items()),
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("52-week high (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
