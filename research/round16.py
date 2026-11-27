"""Round 16 (2026-10-02, nightly lab, extra run): a smaller-company momentum sleeve next to large-cap momentum
(journey/journey.yaml, "Round 16 pre-registered").

Portfolio: 75% core + 25% sleeve, rebalanced monthly, 0.15% per side; compared with the core alone and with 75% core +
25% plain smaller-company market.
  Gate (monthly 1927-07..2015-09, Ken French 6 portfolios ME x prior): core BIG HiPRIOR, sleeve SMALL HiPRIOR, plain =
  mean of the three SMALL portfolios. Sharpe >= core + 0.05 and > plain mix; worst drawdown no deeper than the core's;
  Sharpe gain over the core > 0 in 1927-69 and 1970-2015.
  Window (daily 2015-10-13..2026-09-29, rebalanced on trading day k = 1..5): core SPMO, sleeve XMMO, plain MDY. Median
  Sharpe >= SPMO + 0.05, higher on >= 4 of 5 schedules, median worst drawdown no deeper, Sharpe > plain mix; all again
  through 2025.

  .venv/bin/python research/round16.py run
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
GATE = ("1927-07", "2015-09")
HALVES = [("1927-07", "1969-12"), ("1970-01", "2015-09")]
WINDOW = ("2015-10-13", "2026-09-29")


def gate():
    six = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")
    rf = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")["RF"]
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    six = six.loc[a:z]
    core, sleeve = six["BIG HiPRIOR"], six["SMALL HiPRIOR"]
    plain = six[["SMALL LoPRIOR", "ME1 PRIOR2", "SMALL HiPRIOR"]].mean(axis=1)
    port, pmix = mix_monthly(core, sleeve), mix_monthly(core, plain)
    full = {n: mstats(x, rf) for n, x in (("core", core), ("portfolio", port), ("plain_mix", pmix), ("sleeve", sleeve))}
    halves = []
    for lo, hi in HALVES:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        h = {n: mstats(x.loc[lo:hi], rf) for n, x in (("core", core), ("portfolio", port), ("plain_mix", pmix), ("sleeve", sleeve))}
        h["gain"] = h["portfolio"]["Sharpe"] - h["core"]["Sharpe"]
        halves.append({"span": [str(lo), str(hi)], **h})
    checks = {"sharpe>=core+0.05": full["portfolio"]["Sharpe"] >= full["core"]["Sharpe"] + 0.05,
              "sharpe>plain_mix": full["portfolio"]["Sharpe"] > full["plain_mix"]["Sharpe"],
              "dd_no_deeper": full["portfolio"]["Max drawdown"] >= full["core"]["Max drawdown"],
              "gain_both_halves": all(h["gain"] > 0 for h in halves)}
    return {"full": full, "halves": halves, "checks": checks, "passes": all(checks.values()), "corr_sleeve_core": float(sleeve.corr(core))}


def window():
    E = pd.read_pickle(D / "round16_etfs.pkl")["etfs"]
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    r = E.pct_change()
    a, z = WINDOW
    core, sleeve, plain = (r[t].loc[a:z].fillna(0.0) for t in ("SPMO", "XMMO", "MDY"))
    runs = []
    for k in R5.DAYS:
        port, pmix, alone = R8.mix(core, sleeve, k), R8.mix(core, plain, k), R8.grow(core)
        runs.append({"k": k, **{f"{n}_{p}": R5.stats(x.loc[:R5.CUT] if p == "to_2025" else x, rf)
                                for n, x in (("portfolio", port), ("core", alone), ("plain_mix", pmix)) for p in ("full", "to_2025")}})
    med = lambda key: {m: float(np.median([x[key][m] for x in runs])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")}  # noqa: E731
    out = {"median": {k: med(k) for k in runs[0] if k != "k"}, "runs": runs}
    checks = {}
    for p in ("full", "to_2025"):
        m = out["median"]
        wins = sum(x[f"portfolio_{p}"]["Sharpe"] > x[f"core_{p}"]["Sharpe"] for x in runs)
        checks.update({f"{p}_sharpe>=spmo+0.05": m[f"portfolio_{p}"]["Sharpe"] >= m[f"core_{p}"]["Sharpe"] + 0.05,
                       f"{p}_wins>=4": wins >= 4,
                       f"{p}_dd_no_deeper": m[f"portfolio_{p}"]["Max drawdown"] >= m[f"core_{p}"]["Max drawdown"],
                       f"{p}_sharpe>plain_mix": m[f"portfolio_{p}"]["Sharpe"] > m[f"plain_mix_{p}"]["Sharpe"]})
        out[f"wins_{p}"] = wins
    out.update(checks=checks, passes=all(checks.values()), sleeve=R5.stats(R8.grow(sleeve), rf),
               plain=R5.stats(R8.grow(plain), rf), corr_sleeve_core=float(sleeve.corr(core)))
    return out


def cmd_run():
    g = gate()
    out = {"round": 16, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window()
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round16.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round16.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 16: a smaller-company momentum sleeve next to large-cap momentum", "",
             f"## Gate, 1927-07 to 2015-09 (monthly, Ken French, before trading costs): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("core", "Large-cap momentum (BIG HiPRIOR)"), ("portfolio", "75% large-cap + 25% small-cap momentum"),
                   ("plain_mix", "75% large-cap momentum + 25% small-cap market"), ("sleeve", "Small-cap momentum alone (info)")):
        x = g["full"][n]
        lines.append(f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |")
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: portfolio Sharpe {h['portfolio']['Sharpe']:.2f} vs core {h['core']['Sharpe']:.2f} "
                     f"(gain {h['gain']:+.2f}), plain mix {h['plain_mix']['Sharpe']:.2f}, sleeve alone {h['sleeve']['Sharpe']:.2f}" for h in g["halves"]]
    lines += [f"- Correlation of the sleeve with the core: {g['corr_sleeve_core']:.2f}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29 (daily, SPMO core): {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for n, lab in (("core_full", "SPMO alone"), ("portfolio_full", "75% SPMO + 25% XMMO"), ("plain_mix_full", "75% SPMO + 25% MDY")):
            x = w["median"][n]
            lines.append(f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |")
        for lab, s in (("XMMO alone (info)", w["sleeve"]), ("MDY alone (info)", w["plain"])):
            lines.append(f"| {lab} | {pct(s['CAGR'])} | {s['Sharpe']:.2f} | {pct(s['Volatility'])} | {pct(s['Max drawdown'])} |")
        lines += ["", f"- Higher Sharpe than SPMO on {w['wins_full']} of 5 schedules (through 2025: {w['wins_to_2025']} of 5); "
                  f"sleeve correlation with SPMO {w['corr_sleeve_core']:.2f}", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
