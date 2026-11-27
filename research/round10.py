"""Round 10 (2026-10-01): international momentum next to the US momentum core (journey/journey.yaml, "Round 10
pre-registered").

Portfolio: 75% core + 25% sleeve (half developed ex-US momentum, half emerging-market momentum), rebalanced monthly,
0.15% per side; compared with the core alone and with 75% core + 25% plain international markets.
  Gate (monthly 1991-01..2015-09, Ken French): core = US BIG HiPRIOR, sleeve = developed ex-US and emerging BIG HiPRIOR,
  plain = their markets. Sharpe >= core + 0.05 and > plain mix; worst drawdown no deeper than the core's; Sharpe gain
  over the core positive in 1991-2002 and in 2003-2015.
  Window (daily 2015-10..2026-09, rebalanced on trading day k = 1..5): core SPMO, sleeve IMTM + EEMO, plain EFA + EEM.
  Median Sharpe >= SPMO's, higher on >= 4 of 5 schedules, median worst drawdown no deeper, Sharpe > plain mix; all again
  through 2025.

  .venv/bin/python research/round10.py run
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
import round5 as R5  # noqa: E402
import round8 as R8  # noqa: E402
from data import risk_free_daily  # noqa: E402
from round9 import read_monthly, sharpe  # noqa: E402

D, FR, RESULTS = HERE / "data", HERE / "data" / "french", R1.RESULTS
COST, W = 0.0015, 0.75
GATE = ("1991-01", "2015-09")
HALVES = [("1991-01", "2002-12"), ("2003-01", "2015-09")]
WINDOW = ("2015-10-13", "2026-09-29")


def mix_monthly(core, other, w=W):
    """Monthly returns of w core + (1-w) other, rebalanced every month (cost on the amount moved)."""
    out = []
    for c, o in zip(core, other):
        va, vb = w * (1 + c), (1 - w) * (1 + o)
        tot = va + vb
        tot -= 2 * COST * abs(va - w * tot)
        out.append(tot - 1)
    return pd.Series(out, index=core.index)


def mstats(r, rf):
    eq = (1 + r).cumprod()
    return {"CAGR": float(eq.iloc[-1] ** (12 / len(r)) - 1), "Sharpe": sharpe(r - rf.reindex(r.index)),
            "Max drawdown": float((eq / eq.cummax() - 1).min()), "Volatility": float(r.std(ddof=1) * math.sqrt(12))}


def gate():
    us = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")["BIG HiPRIOR"]
    dev = read_monthly(FR / "Developed_ex_US_6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")["BIG HiPRIOR"]
    em = read_monthly(FR / "Emerging_Markets_6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")["BIG HiPRIOR"]
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    dmk = read_monthly(FR / "Developed_ex_US_3_Factors.csv", "Mkt-RF")
    emk = read_monthly(FR / "Emerging_5_Factors.csv", "Mkt-RF")
    rf = ff["RF"]
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    idx = us.loc[a:z].index
    sleeve = 0.5 * dev.reindex(idx) + 0.5 * em.reindex(idx)
    plain = 0.5 * (dmk["Mkt-RF"] + dmk["RF"]).reindex(idx) + 0.5 * (emk["Mkt-RF"] + emk["RF"]).reindex(idx)
    core = us.reindex(idx)
    port, pmix = mix_monthly(core, sleeve), mix_monthly(core, plain)
    full = {n: mstats(x, rf) for n, x in (("core", core), ("portfolio", port), ("plain_mix", pmix), ("sleeve", sleeve))}
    halves = []
    for lo, hi in HALVES:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        h = {n: mstats(x.loc[lo:hi], rf) for n, x in (("core", core), ("portfolio", port), ("plain_mix", pmix))}
        h["gain"] = h["portfolio"]["Sharpe"] - h["core"]["Sharpe"]
        halves.append({"span": [str(lo), str(hi)], **h})
    checks = {"sharpe>=core+0.05": full["portfolio"]["Sharpe"] >= full["core"]["Sharpe"] + 0.05,
              "sharpe>plain_mix": full["portfolio"]["Sharpe"] > full["plain_mix"]["Sharpe"],
              "dd_no_deeper": full["portfolio"]["Max drawdown"] >= full["core"]["Max drawdown"],
              "gain_both_halves": all(h["gain"] > 0 for h in halves)}
    corr = float(sleeve.corr(core))
    return {"full": full, "halves": halves, "checks": checks, "passes": all(checks.values()), "corr_sleeve_core": corr}


def window():
    E = pd.read_pickle(D / "round10_etfs.pkl")["etfs"]
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    r = E.pct_change()
    a, z = WINDOW
    core = r["SPMO"].loc[a:z].fillna(0.0)
    sleeve = (0.5 * r["IMTM"] + 0.5 * r["EEMO"]).loc[a:z].fillna(0.0)
    plain = (0.5 * r["EFA"] + 0.5 * r["EEM"]).loc[a:z].fillna(0.0)
    runs = []
    for k in R5.DAYS:
        port, pmix = R8.mix(core, sleeve, k), R8.mix(core, plain, k)
        alone = R8.grow(core)
        runs.append({"k": k, **{f"{n}_{p}": R5.stats(x.loc[:R5.CUT] if p == "to_2025" else x, rf)
                                for n, x in (("portfolio", port), ("core", alone), ("plain_mix", pmix)) for p in ("full", "to_2025")}})
    med = lambda key: {m: float(np.median([x[key][m] for x in runs])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")}  # noqa: E731
    out = {"median": {k: med(k) for k in runs[0] if k != "k"}, "runs": runs}
    checks = {}
    for p in ("full", "to_2025"):
        m = out["median"]
        wins = sum(x[f"portfolio_{p}"]["Sharpe"] > x[f"core_{p}"]["Sharpe"] for x in runs)
        checks.update({f"{p}_sharpe>=spmo": m[f"portfolio_{p}"]["Sharpe"] >= m[f"core_{p}"]["Sharpe"], f"{p}_wins>=4": wins >= 4,
                       f"{p}_dd_no_deeper": m[f"portfolio_{p}"]["Max drawdown"] >= m[f"core_{p}"]["Max drawdown"],
                       f"{p}_sharpe>plain_mix": m[f"portfolio_{p}"]["Sharpe"] > m[f"plain_mix_{p}"]["Sharpe"]})
        out[f"wins_{p}"] = wins
    out.update(checks=checks, passes=all(checks.values()), sleeve=R5.stats(R8.grow(sleeve), rf),
               corr_sleeve_core=float(sleeve.corr(core)))
    return out


def cmd_run():
    g, w = gate(), window()
    out = {"round": 10, "gate": g, "window": w, "passes": g["passes"] and w["passes"]}
    (RESULTS / "round10.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round10.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 10: international momentum next to the US momentum core", "",
             f"## Gate, 1991-01 to 2015-09 (monthly, Ken French): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("core", "US momentum (large-cap winners)"), ("portfolio", "75% US momentum + 25% international momentum"),
                   ("plain_mix", "75% US momentum + 25% international markets"), ("sleeve", "International momentum alone")):
        x = g["full"][n]
        lines.append(f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |")
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: portfolio Sharpe {h['portfolio']['Sharpe']:.2f} vs core {h['core']['Sharpe']:.2f} "
                     f"(gain {h['gain']:+.2f}), plain mix {h['plain_mix']['Sharpe']:.2f}" for h in g["halves"]]
    lines += [f"- Correlation of the sleeve with the core: {g['corr_sleeve_core']:.2f}", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), "",
              f"## Window, 2015-10 to 2026-09 (daily, SPMO core): {'PASSES' if w['passes'] else 'fails'}", "",
              "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("core_full", "SPMO alone"), ("portfolio_full", "75% SPMO + 25% IMTM/EEMO"), ("plain_mix_full", "75% SPMO + 25% EFA/EEM")):
        x = w["median"][n]
        lines.append(f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |")
    s = w["sleeve"]
    lines += [f"| International momentum sleeve alone | {pct(s['CAGR'])} | {s['Sharpe']:.2f} | {pct(s['Volatility'])} | {pct(s['Max drawdown'])} |", "",
              f"- Higher Sharpe than SPMO on {w['wins_full']} of 5 schedules (through 2025: {w['wins_to_2025']} of 5); "
              f"sleeve correlation with SPMO {w['corr_sleeve_core']:.2f}", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), "",
              f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window)."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
