"""Round 19 (2026-10-02, nightly lab, second extra run): a gold sleeve next to momentum (journey/journey.yaml,
"Round 19 pre-registered").

Portfolio: 75% momentum core + 25% gold, rebalanced monthly, 0.15% per side; compared with the core alone (75% core +
25% IEF is info only).
  Gate (monthly 2004-12..2015-09): core Ken French BIG HiPRIOR, gold GLD month-end returns. Sharpe >= core + 0.05,
  worst drawdown no deeper, Sharpe gain > 0 in 2004-12..2010-03 and 2010-04..2015-09.
  Window (daily 2015-10-13..2026-09-29, rebalanced on trading day k = 1..5), only if the gate passes: SPMO + GLD vs
  SPMO. Median Sharpe >= SPMO + 0.05, higher on >= 4 of 5 schedules, median worst drawdown no deeper; all again
  through 2025.

  .venv/bin/python research/round19.py run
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
import round8 as R8  # noqa: E402
from data import risk_free_daily  # noqa: E402
from round9 import read_monthly  # noqa: E402
from round10 import mix_monthly, mstats  # noqa: E402

D, FR, RESULTS = HERE / "data", HERE / "data" / "french", R1.RESULTS
GATE = ("2004-12", "2015-09")
HALVES = [("2004-12", "2010-03"), ("2010-04", "2015-09")]
WINDOW = ("2015-10-13", "2026-09-29")


def monthly(px):
    r = px.resample("ME").last().pct_change(fill_method=None)
    r.index = r.index.to_period("M")
    return r


def gate(E):
    mom = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")["BIG HiPRIOR"]
    rf = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")["RF"]
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    core = mom.loc[a:z]
    gold, ief = monthly(E["GLD"]).reindex(core.index), monthly(E["IEF"]).reindex(core.index)
    assert gold.notna().all() and ief.notna().all()
    port, bonds = mix_monthly(core, gold), mix_monthly(core, ief)
    full = {n: mstats(x, rf) for n, x in (("core", core), ("portfolio", port), ("bond_mix", bonds), ("gold", gold))}
    halves = []
    for lo, hi in HALVES:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        h = {n: mstats(x.loc[lo:hi], rf) for n, x in (("core", core), ("portfolio", port), ("bond_mix", bonds), ("gold", gold))}
        h["gain"] = h["portfolio"]["Sharpe"] - h["core"]["Sharpe"]
        h["corr"] = float(gold.loc[lo:hi].corr(core.loc[lo:hi]))
        halves.append({"span": [str(lo), str(hi)], **h})
    checks = {"sharpe>=core+0.05": full["portfolio"]["Sharpe"] >= full["core"]["Sharpe"] + 0.05,
              "dd_no_deeper": full["portfolio"]["Max drawdown"] >= full["core"]["Max drawdown"],
              "gain_both_halves": all(h["gain"] > 0 for h in halves)}
    worst = core.nsmallest(6)
    return {"full": full, "halves": halves, "checks": checks, "passes": all(checks.values()), "corr_gold_core": float(gold.corr(core)),
            "core_worst_months": {str(p): {"core": float(v), "gold": float(gold[p])} for p, v in worst.items()}}


def window(E):
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    r = E.pct_change()
    a, z = WINDOW
    core, gold, ief = (r[t].loc[a:z].fillna(0.0) for t in ("SPMO", "GLD", "IEF"))
    runs = []
    for k in R5.DAYS:
        port, bonds, alone = R8.mix(core, gold, k), R8.mix(core, ief, k), R8.grow(core)
        runs.append({"k": k, **{f"{n}_{p}": R5.stats(x.loc[:R5.CUT] if p == "to_2025" else x, rf)
                                for n, x in (("portfolio", port), ("core", alone), ("bond_mix", bonds)) for p in ("full", "to_2025")},
                     "year_gap": {str(y): float(port[port.index.year == y].iloc[-1] / port[port.index.year < y].iloc[-1]
                                                - alone[alone.index.year == y].iloc[-1] / alone[alone.index.year < y].iloc[-1])
                                  for y in range(2016, 2027)}})
    med = lambda key: {m: float(np.median([x[key][m] for x in runs])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")}  # noqa: E731
    out = {"median": {k: med(k) for k in runs[0] if k not in ("k", "year_gap")}, "runs": runs,
           "median_year_gap": {y: float(np.median([x["year_gap"][y] for x in runs])) for y in runs[0]["year_gap"]}}
    checks = {}
    for p in ("full", "to_2025"):
        m = out["median"]
        wins = sum(x[f"portfolio_{p}"]["Sharpe"] > x[f"core_{p}"]["Sharpe"] for x in runs)
        checks.update({f"{p}_sharpe>=spmo+0.05": m[f"portfolio_{p}"]["Sharpe"] >= m[f"core_{p}"]["Sharpe"] + 0.05,
                       f"{p}_wins>=4": wins >= 4,
                       f"{p}_dd_no_deeper": m[f"portfolio_{p}"]["Max drawdown"] >= m[f"core_{p}"]["Max drawdown"]})
        out[f"wins_{p}"] = wins
    out.update(checks=checks, passes=all(checks.values()), gold=R5.stats(R8.grow(gold), rf), corr_gold_core=float(gold.corr(core)))
    return out


def cmd_run():
    E = pd.read_pickle(D / "round19_etfs.pkl")["etfs"]
    g = gate(E)
    out = {"round": 19, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window(E)
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round19.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round19.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 19: a gold sleeve next to momentum", "",
             f"## Gate, 2004-12 to 2015-09 (monthly; Ken French core, GLD gold): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("core", "Large-cap momentum (BIG HiPRIOR)"), ("portfolio", "75% momentum + 25% gold"),
                   ("bond_mix", "75% momentum + 25% IEF (info)"), ("gold", "Gold alone (GLD, info)")):
        x = g["full"][n]
        lines.append(f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |")
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: portfolio Sharpe {h['portfolio']['Sharpe']:.2f} vs core {h['core']['Sharpe']:.2f} "
                     f"(gain {h['gain']:+.2f}); bond mix {h['bond_mix']['Sharpe']:.2f}; gold alone {h['gold']['Sharpe']:.2f}, "
                     f"correlation {h['corr']:.2f}" for h in g["halves"]]
    lines += [f"- Correlation of gold with the core: {g['corr_gold_core']:.2f}",
              "- Gold in the core's six worst months: " + ", ".join(f"{p} core {pct(v['core'])} / gold {pct(v['gold'])}" for p, v in g["core_worst_months"].items()),
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29 (daily, SPMO core): {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for n, lab in (("core_full", "SPMO alone"), ("portfolio_full", "75% SPMO + 25% GLD"), ("bond_mix_full", "75% SPMO + 25% IEF (info)")):
            x = w["median"][n]
            lines.append(f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |")
        s = w["gold"]
        lines += [f"| GLD alone (info) | {pct(s['CAGR'])} | {s['Sharpe']:.2f} | {pct(s['Volatility'])} | {pct(s['Max drawdown'])} |", "",
                  f"- Higher Sharpe than SPMO on {w['wins_full']} of 5 schedules (through 2025: {w['wins_to_2025']} of 5); "
                  f"gold's correlation with SPMO {w['corr_gold_core']:.2f}",
                  "- Yearly return gap vs SPMO (median): " + ", ".join(f"{y} {v:+.1%}" for y, v in w["median_year_gap"].items()),
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
