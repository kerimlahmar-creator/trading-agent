"""Round 32 (2026-10-02, last of four rounds the user asked for in a row): stocks just removed from the S&P 500
(journey/journey.yaml, "Round 32 pre-registered").

On trading day k (1-5) of each month, hold every stock removed from the point-in-time S&P 500 in the previous 365 days
that is not back in the index and closes at $1 or more that day; equal weight from the next close, drifting, 0.15% per
side (round 12's harness); if none can be held, keep the previous holdings. Comparison: plain top 100 momentum.
  Gate 2003-01-01..2015-09-30: median Sharpe >= plain + 0.05, median worst drawdown no deeper, median gain > 0 in
  2003-01..2009-04 and 2009-05..2015-09.
  Window 2015-10-13..2026-09-29 (only if the gate passes): vs SPMO, the standard window bar.

  .venv/bin/python research/round32.py run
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
import round31 as R31  # noqa: E402
from data import risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
GATE = ("2003-01-01", "2015-09-30")
HALVES = [("2003-01-01", "2009-04-30"), ("2009-05-01", "2015-09-30")]
WINDOW = ("2015-10-13", "2026-09-29")


def removals(close, members):
    """[(date, ticker)] for every ticker in the index on the previous trading day but not on this one."""
    out, prev = [], None
    for d in close.index[close.index >= pd.Timestamp("2002-01-01")]:
        cur = set(members(d))
        if prev is not None:
            out += [(d, t) for t in prev - cur]
        prev = cur
    return out


def picks(close, members, rem, k):
    md = month_day(close.index)
    out, held = {}, []
    for i, d in enumerate(close.index):
        if md[i] != k or d < pd.Timestamp("2002-12-01"):
            continue
        now = set(members(d))
        hold = sorted({t for (dd, t) in rem if d - pd.Timedelta(days=365) < dd <= d and t not in now
                       and t in close.columns and pd.notna(close.at[d, t]) and close.at[d, t] >= 1})
        if hold:
            out[d] = hold
        held.append(len(hold))
    return out, held


def run():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = R31.close_panel(S, G)
    members = S["by_index"]["sp500"].members_on
    rem = removals(close, members)
    priced = []
    for d, t in rem:
        after = close[t].loc[d:].iloc[:10] if t in close.columns else pd.Series(dtype=float)
        priced.append(bool(after.notna().any()))
    by_year = {}
    for (d, t), ok in zip(rem, priced):
        y = by_year.setdefault(str(d.year), [0, 0])
        y[0] += 1
        y[1] += int(ok)
    P = R12.panels(close)
    rows, held_k1 = [], []
    for k in R5.DAYS:
        ch_d, held = picks(close, members, rem, k)
        ch_p = R12.picks(P, members, k, R12.pick_plain)
        rd, _ = R12.simulate(close, ch_d)
        rp, _ = R12.simulate(close, ch_p)
        if k == 1:
            held_k1 = held
        row = {"k": k, "deleted": R31.stats_span(rd, rf, *GATE), "plain": R31.stats_span(rp, rf, *GATE), "r_d": rd, "r_p": rp}
        for j, (a, z) in enumerate(HALVES):
            row[f"half{j + 1}"] = R31.stats_span(rd, rf, a, z)["Sharpe"] - R31.stats_span(rp, rf, a, z)["Sharpe"]
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in ("deleted", "plain")}
    half_gain = [float(np.median([r[f"half{j + 1}"] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["deleted"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["deleted"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    gate = {"median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["deleted"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "removals_by_year": by_year, "avg_held_k1": float(np.mean(held_k1)) if held_k1 else 0.0,
            "max_abs_daily": float(rows[0]["r_d"].loc[GATE[0]:GATE[1]].abs().max())}
    out = {"round": 32, "gate": gate, "window": None}
    if gate["passes"]:
        sys.exit("The gate passed: check the survivorship bias (pre-registered) before running the window.")
    out["passes"] = False
    (RESULTS / "round32.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round32.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g = o["gate"]
    row = lambda lab, x: f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |"  # noqa: E731
    gy = {y: v for y, v in g["removals_by_year"].items() if "2003" <= y <= "2015"}
    tot, pr = sum(v[0] for v in gy.values()), sum(v[1] for v in gy.values())
    lines = ["# Round 32: stocks just removed from the S&P 500", "",
             f"## Gate, 2003-01 to 2015-09 (daily, 0.15% per side): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|",
             row("Removed in the past 12 months, equal weight", g["median"]["deleted"]), row("Plain top 100 momentum", g["median"]["plain"]), "",
             f"- Higher Sharpe than momentum on {g['wins']} of 5 schedules; median gain 2003-01..2009-04 {g['half_gain'][0]:+.2f}, "
             f"2009-05..2015-09 {g['half_gain'][1]:+.2f}",
             f"- Removals 2003-2015: {tot}, of which {pr} ({pr / max(tot, 1):.0%}) have a Yahoo price within 10 trading days after removal; "
             f"average holdings {g['avg_held_k1']:.1f}; largest daily move of the portfolio {g['max_abs_daily']:.1%}",
             "- Removals by year (total / with prices): " + ", ".join(f"{y} {v[0]}/{v[1]}" for y, v in gy.items()),
             "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), "",
             "## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", "",
             f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window)."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": run}[sys.argv[1]]()
