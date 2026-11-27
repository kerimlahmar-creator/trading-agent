"""Round 39 (2026-10-03, nightly lab): winners without the lottery tickets (journey/journey.yaml, "Round 39 pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history) . Take the top 200 by risk-adjusted 12-1 momentum and
hold the 100 with the LOWEST MAX (largest daily return in the last 21 days). Round 12's harness (equal weight, next-close fills, drifting weights, 0.15%
per side). Comparison: top 100 by risk-adjusted 12-1 among all eligible members. Info: the other 100 of the pool
(the highest-MAX winners).
  Gate 2006-01-01..2015-09-30 (round 11 closes to 2013-06-28, round 1 inputs after, as in round 31): median Sharpe >=
  plain + 0.05, median worst drawdown no deeper, median gain > 0 in 2006-2010 and 2011-2015-09.
  Window 2015-10-13..2026-09-29 (same joined prices), only if the gate passes: vs SPMO, standard window bar.

  .venv/bin/python research/round39.py run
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
NAMES = {"dip": "Top 200 winners, the 100 with the lowest MAX (largest daily return in 21 days)",
         "plain": "Top 100 by risk-adjusted 12-1 momentum (comparison)",
         "hot": "The same pool's 100 with the highest MAX (info)"}


def panels(close):
    P = R12.panels(close)
    P["lt"] = close.pct_change(fill_method=None).rolling(21, min_periods=18).max()
    return P


def picks(P, members, k):
    """{rule: {decision date: tickers}} plus the share of eligible members with a MAX."""
    close = P["close"]
    md = month_day(close.index)
    out, cover = {n: {} for n in NAMES}, {}
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist", "lt")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) < POOL:
            continue
        score = row["mom"] / row["sig"]
        out["plain"][d] = list(score.sort_values(ascending=False).index[:N])
        lt = row[row["lt"].notna()]
        cover[d] = len(lt) / len(row)
        if len(lt) < POOL:
            continue
        pool = lt.loc[(lt["mom"] / lt["sig"]).sort_values(ascending=False).index[:POOL], "lt"].sort_values()
        out["dip"][d], out["hot"][d] = list(pool.index[:N]), list(pool.index[N:])
    return out, cover


def span(r, rf, a, z):
    return R5.stats(R12.grow(r.loc[a:z]), rf)


def cmd_run():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = close_panel(S, G)
    P = panels(close)
    members = S["by_index"]["sp500"].members_on
    runs, cover, first = [], {}, {}
    for k in R5.DAYS:
        ch, cov = picks(P, members, k)
        if k == 1:
            cover = cov
        first[k] = str(min(ch["dip"]).date())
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
        row["corr"] = float(x["dip"].loc[GATE[0]:GATE[1]].corr(x["plain"].loc[GATE[0]:GATE[1]]))
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in NAMES}
    half_gain = [float(np.median([r["halves_dip"][j] - r["halves_plain"][j] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["dip"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["dip"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    gc = [v for d, v in cover.items() if GATE[0] <= str(d.date()) <= GATE[1]]
    gate = {"span": list(GATE), "median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["dip"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover": {n: float(np.median([r["turnover_" + n] for r in rows])) for n in NAMES},
            "corr": float(np.median([r["corr"] for r in rows])), "first_dip_pick": first,
            "share_with_1m": {"median": float(np.median(gc)), "min": float(np.min(gc))},
            "runs": [{"k": r["k"], **{n: r[n]["Sharpe"] for n in NAMES}, **{"dd_" + n: r[n]["Max drawdown"] for n in NAMES}} for r in rows]}
    out = {"round": 39, "gate": gate, "window": None}
    if gate["passes"]:
        a, z = WINDOW
        spmo = F["SPMO"].dropna()
        j = R5.judge([R12.grow(x["dip"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])
        gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
        wchecks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
                   (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
        out["window"] = {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": wchecks, "passes": all(wchecks.values()),
                         "plain_median": R5.judge([R12.grow(x["plain"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])["median"],
                         "spmo": R5.stats(spmo.loc[a:z], rf)}
    out["passes"] = gate["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round39.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round39.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 39: winners without the lottery tickets (low MAX)", "",
             f"## Gate, 2006-01 to 2015-09: {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown | Turnover/yr |",
             "|---|---|---|---|---|---|"]
    for n, lab in NAMES.items():
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} | {pct(g['turnover'][n])} |")
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2006-2010 "
              f"{g['half_gain'][0]:+.2f}, 2011-2015 {g['half_gain'][1]:+.2f}",
              f"- Daily return correlation with the comparison {g['corr']:.2f}; eligible members with a MAX: median "
              f"{g['share_with_1m']['median']:.0%} (lowest {g['share_with_1m']['min']:.0%}); first low-MAX pick "
              f"{min(g['first_dip_pick'].values())}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("Low-MAX winners (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
