"""Round 43 (2026-10-08, nightly lab): winners about to report earnings (journey/journey.yaml, "Round 43 pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history); keep the top
200 by risk-adjusted 12-1 momentum. Expected days to the next earnings report = earliest earnings 8-K filed in
(d - 365, d - 274] (round 7's EDGAR dates, round 6's ticker -> CIK map) + 365 - d, floored at 0. Hold the 100 with the
fewest expected days (names without a year-ago filing last; ties by momentum). Round 12's harness (equal weight,
next-close fills, drifting weights, 0.15% per side). Comparison: top 100 by risk-adjusted 12-1. Info: the other 100 of
the top 200; share of picks that actually filed an earnings 8-K within 35 days.
  Gate 2006-01-01..2015-09-30 (round 11 closes to 2013-06-28, round 1 inputs after, as in round 31): median Sharpe >=
  plain + 0.05, median worst drawdown no deeper, median gain > 0 in 2006-2010 and 2011-2015-09.
  Window 2015-10-13..2026-09-29 (same joined prices), only if the gate passes: vs SPMO, standard window bar.

  .venv/bin/python research/round43.py run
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
from round31 import close_panel  # noqa: E402
from data import risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
N, POOL = 100, 200
GATE = ("2006-01-01", "2015-09-30")
HALVES = [("2006-01-01", "2010-12-31"), ("2011-01-01", "2015-09-30")]
WINDOW = ("2015-10-13", "2026-09-29")
NAMES = {"report": "Top-200 winners expected to report soonest (100)",
         "plain": "Top 100 by risk-adjusted 12-1 momentum (comparison)",
         "late": "Other 100 of the top 200, reporting latest (info)"}


def filings():
    """{ticker: sorted datetime64 array of earnings 8-K filing dates}."""
    ea, cik = pd.read_pickle(D / "round7_earnings_dates.pkl"), pd.read_pickle(D / "round6_cik.pkl")
    ea["filed"] = pd.to_datetime(ea["filed"])
    by = ea.groupby("cik")["filed"].apply(lambda s: s.drop_duplicates().sort_values().to_numpy())
    out = {}
    for t, cs in cik.items():
        arr = [by[c] for c in cs if c in by.index]
        if arr:
            out[t] = np.unique(np.concatenate(arr))
    return out


def days_to(f, t, d):
    a = f.get(t)
    if a is None:
        return np.inf
    lo, hi = np.datetime64(d - pd.Timedelta(days=365)), np.datetime64(d - pd.Timedelta(days=274))
    j = a.searchsorted(lo, side="right")
    if j >= len(a) or a[j] > hi:
        return np.inf
    return max(0.0, float((pd.Timestamp(a[j]) + pd.Timedelta(days=365) - d).days))


def reported(f, t, d):
    a = f.get(t)
    if a is None:
        return False
    j = a.searchsorted(np.datetime64(d), side="right")
    return bool(j < len(a) and a[j] <= np.datetime64(d + pd.Timedelta(days=35)))


def picks(P, members, k, f):
    close = P["close"]
    md = month_day(close.index)
    out, hit = {n: {} for n in NAMES}, []
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) < POOL:
            continue
        score = (row["mom"] / row["sig"]).sort_values(ascending=False)
        pool = pd.DataFrame({"score": score.iloc[:POOL]})
        pool["days"] = [days_to(f, t, d) for t in pool.index]
        order = list(pool.sort_values(["days", "score"], ascending=[True, False]).index)
        out["plain"][d] = list(score.index[:N])
        out["report"][d], out["late"][d] = order[:N], order[N:]
        hit.append((d, float(np.mean([reported(f, t, d) for t in order[:N]])), float(np.mean([reported(f, t, d) for t in order[N:]])),
                    int(np.isfinite(pool["days"]).sum())))
    return out, hit


def span(r, rf, a, z):
    return R5.stats(R12.grow(r.loc[a:z]), rf)


def cmd_run():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = close_panel(S, G)
    P = R12.panels(close)
    f = filings()
    members = S["by_index"]["sp500"].members_on
    runs, hits = [], []
    for k in R5.DAYS:
        ch, hit = picks(P, members, k, f)
        if k == 1:
            hits = hit
        x = {"k": k}
        for n in NAMES:
            x[n], x["turn_" + n] = R12.simulate(close, ch[n])
        runs.append(x)
    rows = []
    for x in runs:
        row = {"k": x["k"]}
        for n in NAMES:
            row[n] = span(x[n], rf, *GATE)
            row["halves_" + n] = [span(x[n], rf, a, z)["Sharpe"] for a, z in HALVES]
            t = x["turn_" + n].loc[GATE[0]:GATE[1]]
            row["turnover_" + n] = float(t.sum() / 2 / (len(x[n].loc[GATE[0]:GATE[1]]) / 252))
        row["corr"] = float(x["report"].loc[GATE[0]:GATE[1]].corr(x["plain"].loc[GATE[0]:GATE[1]]))
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in NAMES}
    half_gain = [float(np.median([r["halves_report"][j] - r["halves_plain"][j] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["report"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["report"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    hg = [h for h in hits if GATE[0] <= str(h[0].date()) <= GATE[1]]
    gate = {"span": list(GATE), "median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["report"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover": {n: float(np.median([r["turnover_" + n] for r in rows])) for n in NAMES},
            "halves": {n: [float(np.median([r["halves_" + n][j] for r in rows])) for j in range(2)] for n in NAMES},
            "corr": float(np.median([r["corr"] for r in rows])),
            "reported_within_35d": {"report": float(np.mean([h[1] for h in hg])), "late": float(np.mean([h[2] for h in hg]))},
            "pool_with_calendar": float(np.median([h[3] for h in hg])),
            "runs": [{"k": r["k"], **{n: r[n]["Sharpe"] for n in NAMES}, **{"dd_" + n: r[n]["Max drawdown"] for n in NAMES}} for r in rows]}
    out = {"round": 43, "gate": gate, "window": None}
    if gate["passes"]:
        a, z = WINDOW
        spmo = F["SPMO"].dropna()
        j = R5.judge([R12.grow(x["report"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])
        gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
        wchecks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
                   (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
        out["window"] = {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": wchecks, "passes": all(wchecks.values()),
                         "plain_median": R5.judge([R12.grow(x["plain"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])["median"],
                         "spmo": R5.stats(spmo.loc[a:z], rf)}
    out["passes"] = gate["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round43.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round43.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 43: winners about to report earnings", "",
             f"## Gate, 2006-01 to 2015-09 (daily, PIT S&P 500, 0.15% per side): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown | Turnover/yr | Sharpe 2006-10 | Sharpe 2011-15 |",
             "|---|---|---|---|---|---|---|---|"]
    for n, lab in NAMES.items():
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} | "
                     f"{pct(g['turnover'][n])} | {g['halves'][n][0]:.2f} | {g['halves'][n][1]:.2f} |")
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2006-2010 "
              f"{g['half_gain'][0]:+.2f}, 2011-2015 {g['half_gain'][1]:+.2f}",
              f"- Daily return correlation with the comparison {g['corr']:.2f}",
              f"- Calendar check (decision day 1): {pct(g['reported_within_35d']['report'])} of picks filed an earnings 8-K within "
              f"35 days, vs {pct(g['reported_within_35d']['late'])} of the other 100; median {g['pool_with_calendar']:.0f} of the "
              "top 200 had a year-ago filing",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("Soonest reporters (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
