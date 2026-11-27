"""Round 35 (2026-10-02, nightly lab): hold momentum only at the turn of the month (journey/journey.yaml,
"Round 35 pre-registered").

Winners on days -1..+3 (the last trading day of a month and the first three of the next), T-bills on every other day.
Bought at the close of day -2, sold at the close of day +3, 0.15% per side on the whole portfolio (0.3% a month).
Comparison: the winners held every day.
  Gate (daily, Ken French, frozen gate_inputs.pkl): Hi PRIOR value-weighted decile, daily RF, compounded to months,
  1927-07..2015-09. Sharpe >= always + 0.05, worst drawdown no deeper, gain > 0 in 1927-69, 1970-2015 and 1988-2015.
  Info: before costs; the same rule on the market; share of the winners' excess return earned on those days.
  Window (daily 2015-10-13..2026-09-29), only if the gate passes: SPMO on days -1..+3, ^IRX T-bills otherwise; one
  schedule. Sharpe >= SPMO + 0.05, worst drawdown no deeper, again through 2025.

  .venv/bin/python research/round35.py run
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
from council_gate import read_section, FROZEN, FACTORS_CSV  # noqa: E402
from data import risk_free_daily  # noqa: E402
from round10 import mstats  # noqa: E402

RESULTS = R1.RESULTS
COST = 0.0015
GATE = ("1927-07-01", "2015-09-30")
CHECKS = {"1927-69": ("1927-07-01", "1969-12-31"), "1970-2015": ("1970-01-01", "2015-09-30"),
          "1988-2015": ("1988-01-01", "2015-09-30")}
WINDOW = ("2015-10-13", "2026-09-29")


def tom_days(idx):
    """True on the last trading day of each month and the first three trading days of each month."""
    m = idx.to_period("M")
    s = pd.Series(1, index=idx)
    fwd = s.groupby(m).cumsum()
    back = s[::-1].groupby(m[::-1]).cumsum()[::-1]
    return ((fwd <= 3) | (back == 1)).to_numpy()


def tom(r, rf, cost=COST):
    """Daily returns: r on turn-of-the-month days, rf otherwise; one side charged on each block's first and last day."""
    on = tom_days(r.index)
    out = np.where(on, r.to_numpy(), rf.reindex(r.index).fillna(0.0).to_numpy())
    prev, nxt = np.r_[False, on[:-1]], np.r_[on[1:], False]
    enter, leave = on & ~prev, on & ~nxt
    out = (1 + out) * (1 - cost * enter) * (1 - cost * leave) - 1
    return pd.Series(out, index=r.index), on


def monthly(r):
    return r.groupby(r.index.to_period("M")).apply(lambda x: (1 + x).prod() - 1)


def gate():
    G = pd.read_pickle(FROZEN)
    ff = read_section(FACTORS_CSV, "Mkt-RF")
    mom = G["mom_hi"].loc[GATE[0]:GATE[1]]
    rf_d = G["rf"].reindex(mom.index).fillna(0.0)
    mkt = (ff["Mkt-RF"] + ff["RF"]).reindex(mom.index)
    assert mom.notna().all() and mkt.notna().all(), "gaps in the gate data"
    cand, on = tom(mom, rf_d)
    series = {"tom": cand, "always": mom, "tom_before_costs": tom(mom, rf_d, 0.0)[0],
              "market_tom": tom(mkt, rf_d)[0], "market": mkt}
    rf_m = monthly(rf_d)
    M = {n: monthly(x) for n, x in series.items()}
    full = {n: mstats(x, rf_m) for n, x in M.items()}
    sub = {}
    for lab, (a, z) in CHECKS.items():
        a, z = pd.Period(a[:7], "M"), pd.Period(z[:7], "M")
        h = {n: mstats(M[n].loc[a:z], rf_m)["Sharpe"] for n in ("tom", "always", "tom_before_costs", "market_tom", "market")}
        h["gain"] = h["tom"] - h["always"]
        sub[lab] = h
    ex = mom - rf_d
    share = {lab: float(ex.loc[a:z][on[(mom.index >= a) & (mom.index <= z)]].sum() / ex.loc[a:z].sum())
             for lab, (a, z) in {"1927-2015": GATE, **CHECKS}.items()}
    avg = {"tom_day": float(ex[on].mean()), "other_day": float(ex[~on].mean()), "share_of_days": float(on.mean())}
    checks = {"sharpe>=always+0.05": full["tom"]["Sharpe"] >= full["always"]["Sharpe"] + 0.05,
              "dd_no_deeper": full["tom"]["Max drawdown"] >= full["always"]["Max drawdown"],
              **{f"gain_{lab}": sub[lab]["gain"] > 0 for lab in CHECKS}}
    return {"full": full, "sub": sub, "share_excess_on_tom": share, "avg_daily_excess": avg, "checks": checks,
            "passes": all(checks.values())}


def window():
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    spmo = F["SPMO"].dropna()
    out = {}
    for lab, end in (("full", WINDOW[1]), ("to_2025", R5.CUT)):
        r = spmo.loc[WINDOW[0]:end].pct_change().dropna()
        c, _ = tom(r, rf)
        out[lab] = {"tom": R5.stats((1 + c).cumprod() * 100_000, rf), "spmo": R5.stats(spmo.loc[WINDOW[0]:end], rf)}
    checks = {f"{p}_{c}": ok for p in out for c, ok in
              (("sharpe>=spmo+0.05", out[p]["tom"]["Sharpe"] >= out[p]["spmo"]["Sharpe"] + 0.05),
               ("dd_no_deeper", out[p]["tom"]["Max drawdown"] >= out[p]["spmo"]["Max drawdown"]))}
    return {"stats": out, "checks": checks, "passes": all(checks.values())}


def cmd_run():
    g = gate()
    out = {"round": 35, "gate": g, "window": window() if g["passes"] else None}
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round35.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round35.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 35: momentum only at the turn of the month (days -1 to +3)", "",
             f"## Gate, 1927-07 to 2015-09 (Ken French daily, monthly Sharpe): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("tom", "Winners on days -1..+3, T-bills otherwise (0.3%/month)"), ("always", "Winners every day (comparison)"),
                   ("tom_before_costs", "Turn of the month, before costs (info)"), ("market_tom", "Market, turn of the month (info)"),
                   ("market", "Market every day (info)")):
        m = g["full"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
    lines += ["", "| Period | Turn of month | Every day | Gain | Before costs | Market TOM | Market |", "|---|---|---|---|---|---|---|"]
    for lab, h in g["sub"].items():
        lines.append(f"| {lab} | {h['tom']:.2f} | {h['always']:.2f} | {h['gain']:+.2f} | {h['tom_before_costs']:.2f} | {h['market_tom']:.2f} | {h['market']:.2f} |")
    a = g["avg_daily_excess"]
    lines += ["", f"- Turn-of-month days are {pct(a['share_of_days'])} of days; the winners' average daily excess return was "
              f"{a['tom_day']:.3%} on them vs {a['other_day']:.3%} on other days",
              "- Share of the winners' summed daily excess return earned on turn-of-month days: "
              + ", ".join(f"{k} {v:.0%}" for k, v in g["share_excess_on_tom"].items()),
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Span | Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|---|"]
        for p, st in w["stats"].items():
            for n in ("tom", "spmo"):
                m = st[n]
                lines.append(f"| {p} | {n} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
