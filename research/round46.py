"""Round 46 (2026-10-09, nightly lab): region rotation of momentum, US vs developed ex-US (journey/journey.yaml,
"Round 46 pre-registered").

  Gate (monthly, Ken French value-weighted, USD): US BIG HiPRIOR and Developed ex-US BIG HiPRIOR. At each month-end hold
  next month the one with the higher compounded return over the last 12 months; 0.3% off in a month that starts with a
  switch. 1991-11..2015-09 vs US BIG HiPRIOR held: Sharpe >= + 0.05, worst drawdown no deeper, gain > 0 in
  1991-11..2003-09 and 2003-10..2015-09. Info: developed alone, fixed 50/50, months abroad, switches per year.
  Window (daily, only if the gate passes): SPMO vs IMTM by 252-day return on trading day k (1..5), next-close switch,
  0.15% per side, from the first day both have 252 days of history to 2026-09-29; standard bar vs SPMO.

  .venv/bin/python research/round46.py run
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
from data import risk_free_daily  # noqa: E402
from round9 import read_monthly  # noqa: E402
from round10 import mstats  # noqa: E402
from strategy import month_day  # noqa: E402

D, FR, RESULTS = HERE / "data", HERE / "data" / "french", R1.RESULTS
VW = "Average Value Weighted Returns -- Monthly"
GATE = ("1991-11", "2015-09")
HALVES = [("1991-11", "2003-09"), ("2003-10", "2015-09")]
SWITCH_COST = 0.003
WINDOW_END = "2026-09-29"
NAMES = {"rotation": "Rotation: higher 12-month return of US / developed ex-US momentum",
         "us": "US large-cap momentum held (comparison)",
         "dev": "Developed ex-US large-cap momentum held (info)",
         "mix": "Fixed 50/50, rebalanced monthly (info)"}


def rotate(R):
    """R: monthly returns, columns us/dev. Signal on months m-12..m-1, held in month m."""
    cum = (1 + R).rolling(12, min_periods=12).apply(np.prod, raw=True) - 1
    out, held, prev = {}, {}, None
    for k in range(12, len(R)):
        pick = cum.iloc[k - 1].idxmax()
        r = float(R.iloc[k][pick])
        if prev is not None and pick != prev:
            r -= SWITCH_COST
        out[R.index[k]], held[R.index[k]], prev = r, pick, pick
    return pd.Series(out), pd.Series(held)


def gate():
    us = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", VW)["BIG HiPRIOR"]
    dev = read_monthly(FR / "Developed_ex_US_6_Portfolios_ME_Prior_12_2.csv", VW)["BIG HiPRIOR"]
    rf = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")["RF"]
    R = pd.DataFrame({"us": us, "dev": dev}).dropna()
    rot, held = rotate(R)
    a, z = (pd.Period(x, "M") for x in GATE)
    s = {"rotation": rot, "us": R["us"], "dev": R["dev"], "mix": R.mean(axis=1)}
    s = {n: x.loc[a:z] for n, x in s.items()}
    assert all(len(x) == len(s["rotation"]) and x.notna().all() for x in s.values())
    h = held.loc[a:z]
    full = {n: mstats(x, rf) for n, x in s.items()}
    halves = []
    for lo, hi in HALVES:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        x = {n: mstats(s[n].loc[lo:hi], rf) for n in s}
        halves.append({"span": [str(lo), str(hi)], **x, "gain": x["rotation"]["Sharpe"] - x["us"]["Sharpe"],
                       "abroad": float((h.loc[lo:hi] == "dev").mean())})
    checks = {"sharpe>=us+0.05": full["rotation"]["Sharpe"] >= full["us"]["Sharpe"] + 0.05,
              "dd_no_deeper": full["rotation"]["Max drawdown"] >= full["us"]["Max drawdown"],
              "gain_both_halves": all(x["gain"] > 0 for x in halves)}
    sw = int((h != h.shift()).iloc[1:].sum())
    # info: average monthly return in the months held abroad vs the US momentum return in those months
    ab = h[h == "dev"].index
    return {"span": list(GATE), "months": len(h), "full": full, "halves": halves, "checks": checks,
            "passes": all(checks.values()), "abroad": float((h == "dev").mean()), "switches_per_year": sw / (len(h) / 12),
            "corr_us_dev": float(s["us"].corr(s["dev"])),
            "abroad_months_edge": float((s["dev"].loc[ab] - s["us"].loc[ab]).mean()) if len(ab) else None,
            "home_months_edge": float((s["us"].drop(ab) - s["dev"].drop(ab)).mean())}


def etf_rotate(a, b, rf, k):
    """Hold a or b, whichever had the higher 252-day return on trading day k; switch at the next close."""
    idx = a.dropna().index.intersection(b.dropna().index)
    a, b = a.reindex(idx), b.reindex(idx)
    ra, rb = a.pct_change().fillna(0.0).to_numpy(), b.pct_change().fillna(0.0).to_numpy()
    sa, sb = (a / a.shift(252) - 1).to_numpy(), (b / b.shift(252) - 1).to_numpy()
    md = month_day(idx)
    state, nxt, v, out, dates = None, None, 100_000.0, [], []
    for t in range(len(idx)):
        if state is not None:
            v *= 1 + (ra[t] if state == "a" else rb[t])
        if nxt is not None:
            if state is not None and nxt != state:
                v *= 1 - 2 * R5.COST
            if state is None:
                v *= 1 - R5.COST
            state, nxt = nxt, None
        if state is not None:
            out.append(v)
            dates.append(idx[t])
        if md[t] == k and np.isfinite(sa[t]) and np.isfinite(sb[t]):
            nxt = "a" if sa[t] >= sb[t] else "b"
    return pd.Series(out, index=dates)


def window():
    E = pd.read_pickle(D / "round10_etfs.pkl")["etfs"]
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    spmo, imtm = F["SPMO"].dropna().loc[:WINDOW_END], E["IMTM"].dropna().loc[:WINDOW_END]
    curves = [etf_rotate(spmo, imtm, rf, k) for k in R5.DAYS]
    j = R5.judge(curves, spmo, rf, [[k] for k in R5.DAYS])
    gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
    checks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
              (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4),
               ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
    first = curves[0].index[0]
    return {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": checks, "passes": all(checks.values()),
            "first_day": str(first.date()), "spmo": R5.stats(spmo.loc[first:], rf), "imtm": R5.stats(imtm.loc[first:], rf)}


def cmd_run():
    g = gate()
    out = {"round": 46, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window()
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round46.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round46.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    row = lambda lab, x: f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 46: region rotation of momentum (US vs developed ex-US)", "",
             f"## Gate, {g['span'][0]} to {g['span'][1]} (monthly, Ken French, US dollars, 0.3% per switch): "
             f"{'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    lines += [row(lab, g["full"][n]) for n, lab in NAMES.items()]
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: rotation Sharpe {h['rotation']['Sharpe']:.2f} vs US "
                     f"{h['us']['Sharpe']:.2f} (gain {h['gain']:+.2f}); held abroad {pct(h['abroad'])} of months" for h in g["halves"]]
    lines += [f"- Held abroad {pct(g['abroad'])} of months; {g['switches_per_year']:.1f} switches a year; "
              f"correlation of US with developed ex-US momentum {g['corr_us_dev']:.2f}",
              f"- Average monthly edge of the region held over the other: abroad months "
              f"{pct(g['abroad_months_edge']) if g['abroad_months_edge'] is not None else 'n/a'}, home months {pct(g['home_months_edge'])}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, {w['first_day']} to {WINDOW_END} (daily, SPMO / IMTM rotation): {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|",
                  row("SPMO", w["spmo"]), row("Rotation (median of 5 schedules)", w["median"]["full"]), row("IMTM (info)", w["imtm"]),
                  "", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules",
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
