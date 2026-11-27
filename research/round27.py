"""Round 27 (2026-10-02, one-off lab round the user picked from a brainstorm): low-accrual companies held on their own
(journey/journey.yaml, "Round 27 pre-registered").

  Gate (monthly 1963-07..2015-09, Ken French, before costs): screen = Lo 20 (Portfolios Formed on Accruals,
  value-weighted), comparison BIG HiPRIOR, market Mkt-RF + RF. Sharpe >= comparison + 0.05 and > market; worst drawdown
  no deeper; Sharpe gain > 0 in 1963-07..1989-08 and 1989-09..2015-09, and in 1996-01..2015-09 (after Sloan's paper).
  Info: Hi 20, Lo 10, Hi 10.
  Window, only if the gate passes: a point-in-time S&P 500 low-accrual portfolio built from SEC filings, as
  pre-registered. It isn't built yet: if the gate passes it is written to that specification before it is run.

  .venv/bin/python research/round27.py run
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

FR, RESULTS = HERE / "data" / "french", R1.RESULTS
GATE = ("1963-07", "2015-09")
HALVES = [("1963-07", "1989-08"), ("1989-09", "2015-09")]
POST = ("1996-01", "2015-09")
LABELS = {"screen": "Lowest 20% accruals (Lo 20)", "comparison": "Large-cap momentum (BIG HiPRIOR, SPMO stand-in)",
          "market": "Market", "hi20": "Info: highest 20% accruals (Hi 20)", "lo10": "Info: lowest 10% accruals (Lo 10)",
          "hi10": "Info: highest 10% accruals (Hi 10)"}


def gate():
    ac = read_monthly(FR / "Portfolios_Formed_on_AC.csv", "Value Weighted Returns -- Monthly")
    pri = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    rf = ff["RF"]
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    series = {"screen": ac["Lo 20"], "comparison": pri["BIG HiPRIOR"], "market": ff["Mkt-RF"] + ff["RF"],
              "hi20": ac["Hi 20"], "lo10": ac["Lo 10"], "hi10": ac["Hi 10"]}
    series = {n: s.loc[a:z] for n, s in series.items()}
    assert all(s.notna().all() and len(s) == len(series["screen"]) for s in series.values()), "gaps in the gate data"
    full = {n: mstats(s, rf) for n, s in series.items()}
    periods = []
    for lo, hi in HALVES + [POST]:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        h = {n: mstats(s.loc[lo:hi], rf) for n, s in series.items()}
        h["gain"] = h["screen"]["Sharpe"] - h["comparison"]["Sharpe"]
        periods.append({"span": [str(lo), str(hi)], **h})
    halves, post = periods[:2], periods[2]
    checks = {"sharpe>=comparison+0.05": full["screen"]["Sharpe"] >= full["comparison"]["Sharpe"] + 0.05,
              "sharpe>market": full["screen"]["Sharpe"] > full["market"]["Sharpe"],
              "dd_no_deeper": full["screen"]["Max drawdown"] >= full["comparison"]["Max drawdown"],
              "gain_both_halves": all(h["gain"] > 0 for h in halves),
              "gain_after_1996": post["gain"] > 0}
    dd = {}
    for n in ("screen", "comparison"):
        eq = (1 + series[n]).cumprod()
        d = eq / eq.cummax().clip(lower=1.0) - 1
        t = d.idxmin()
        dd[n] = {"peak": str(eq.loc[:t].idxmax()), "trough": str(t)}
    spread = (series["screen"] - series["hi20"])
    return {"full": full, "halves": halves, "post": post, "checks": checks, "passes": all(checks.values()),
            "drawdown_dates": dd, "corr_screen_comparison": float(series["screen"].corr(series["comparison"])),
            "corr_screen_market": float(series["screen"].corr(series["market"])), "months": len(series["screen"]),
            "lo_minus_hi_by_period": {f"{a}..{z}": float(spread.loc[pd.Period(a, 'M'):pd.Period(z, 'M')].mean() * 12)
                                      for a, z in HALVES + [POST]}}


def cmd_run():
    g = gate()
    out = {"round": 27, "gate": g, "window": None}
    if g["passes"]:
        sys.exit("The gate passed: build the pre-registered SEC window before running it (see the journey entry).")
    out["passes"] = False
    (RESULTS / "round27.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round27.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    row = lambda lab, x: f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |"  # noqa: E731
    g = o["gate"]
    lines = ["# Round 27: low-accrual companies", "",
             f"## Gate, 1963-07 to 2015-09 (monthly, Ken French, before trading costs): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in LABELS.items():
        lines.append(row(lab, g["full"][n]))
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: screen Sharpe {h['screen']['Sharpe']:.2f} vs comparison "
                     f"{h['comparison']['Sharpe']:.2f} (gain {h['gain']:+.2f}), market {h['market']['Sharpe']:.2f}, highest "
                     f"accruals {h['hi20']['Sharpe']:.2f}" for h in g["halves"] + [g["post"]]]
    dd = g["drawdown_dates"]
    lines += ["- Lowest minus highest 20% accruals, average a year: " + "; ".join(f"{k} {v:+.1%}" for k, v in g["lo_minus_hi_by_period"].items()),
              f"- {g['months']} months; correlation of the screen with momentum {g['corr_screen_comparison']:.2f}, with the "
              f"market {g['corr_screen_market']:.2f}",
              f"- Worst drawdown: screen {dd['screen']['peak']} to {dd['screen']['trough']}; comparison "
              f"{dd['comparison']['peak']} to {dd['comparison']['trough']}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), "",
              "## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", "",
              f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window)."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
