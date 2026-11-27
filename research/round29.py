"""Round 29 (2026-10-02, one of four rounds the user asked for in a row): low-volatility stocks held on their own
(journey/journey.yaml, "Round 29 pre-registered").

  Gate (monthly 1963-07..2015-09, Ken French Portfolios Formed on Variance, value-weighted, before costs): screen Lo 20,
  comparison BIG HiPRIOR, market Mkt-RF + RF. Sharpe >= comparison + 0.05 and > market; worst drawdown no deeper; gain
  > 0 in 1963-07..1989-08 and 1989-09..2015-09. Info: Hi 20, Lo 10, market minus Hi 20 (previous-month market values).
  Window (only if the gate passes): SPLV buy and hold vs SPMO, as pre-registered.

  .venv/bin/python research/round29.py run
"""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import round1 as R1  # noqa: E402
from round9 import read_monthly  # noqa: E402
from round10 import mstats  # noqa: E402
from round28 import combine, read_raw  # noqa: E402

FR, RESULTS = HERE / "data" / "french", R1.RESULTS
GATE, HALVES = ("1963-07", "2015-09"), [("1963-07", "1989-08"), ("1989-09", "2015-09")]
VAR = FR / "Portfolios_Formed_on_VAR.csv"


def gate():
    v = read_monthly(VAR, "Value Weighted Returns -- Monthly")
    caps = read_raw(VAR, "Number of Firms in Portfolios") * read_raw(VAR, "Average Firm Size")
    q = ["Lo 20", "Qnt 2", "Qnt 3", "Qnt 4", "Hi 20"]
    pri = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    rf = ff["RF"]
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    series = {"screen": v["Lo 20"], "comparison": pri["BIG HiPRIOR"], "market": ff["Mkt-RF"] + ff["RF"],
              "hi20": v["Hi 20"], "lo10": v["Lo 10"], "mkt_ex_hi20": combine(v, caps, q[:4]), "var_universe": combine(v, caps, q)}
    series = {n: s.loc[a:z] for n, s in series.items()}
    series["mkt_ex_hi20"], series["var_universe"] = series["mkt_ex_hi20"].iloc[1:], series["var_universe"].iloc[1:]  # weights need a prior month
    full = {n: mstats(s.dropna(), rf) for n, s in series.items()}
    halves = []
    for lo, hi in HALVES:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        h = {n: mstats(s.loc[lo:hi].dropna(), rf) for n, s in series.items()}
        h["gain"] = h["screen"]["Sharpe"] - h["comparison"]["Sharpe"]
        halves.append({"span": [str(lo), str(hi)], **h})
    checks = {"sharpe>=comparison+0.05": full["screen"]["Sharpe"] >= full["comparison"]["Sharpe"] + 0.05,
              "sharpe>market": full["screen"]["Sharpe"] > full["market"]["Sharpe"],
              "dd_no_deeper": full["screen"]["Max drawdown"] >= full["comparison"]["Max drawdown"],
              "gain_both_halves": all(h["gain"] > 0 for h in halves)}
    return {"full": full, "halves": halves, "checks": checks, "passes": all(checks.values()),
            "corr_screen_comparison": float(series["screen"].corr(series["comparison"])),
            "corr_screen_market": float(series["screen"].corr(series["market"]))}


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g = o["gate"]
    lab = {"screen": "Calmest 20% (Lo 20)", "comparison": "Large-cap momentum (BIG HiPRIOR)", "market": "Market",
           "hi20": "Info: most volatile 20% (Hi 20)", "lo10": "Info: calmest 10% (Lo 10)",
           "mkt_ex_hi20": "Info: market minus the most volatile 20%", "var_universe": "Info: all five quintiles combined"}
    lines = ["# Round 29: low-volatility stocks", "",
             f"## Gate, 1963-07 to 2015-09 (monthly, Ken French, before costs): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    lines += [f"| {lab[n]} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |" for n, x in g["full"].items()]
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: screen {h['screen']['Sharpe']:.2f} vs momentum {h['comparison']['Sharpe']:.2f} "
                     f"(gain {h['gain']:+.2f}), market {h['market']['Sharpe']:.2f}, most volatile {h['hi20']['Sharpe']:.2f}" for h in g["halves"]]
    lines += [f"- Correlation with momentum {g['corr_screen_comparison']:.2f}, with the market {g['corr_screen_market']:.2f}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), "",
              "## Window: " + ("to be run" if g["passes"] else "not run (the gate failed, as pre-registered)"), "",
              f"**Overall: {'gate passed' if g['passes'] else 'does not pass'}**"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    g = gate()
    out = {"round": 29, "gate": g, "window": None, "passes": False}
    (RESULTS / "round29.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round29.md").write_text(report(out))
    print(report(out))
