"""Round 33 (2026-10-02, one-off lab round the user picked from a brainstorm): cheap and profitable large companies
(journey/journey.yaml, "Round 33 pre-registered").

  Gate (monthly 1963-08..2015-09, Ken French 32 portfolios on size x B/M x OP, 2x4x4, before costs): screen = big
  companies in the top two B/M and top two OP quartiles (4 portfolios) combined by previous-month market value;
  comparison BIG HiPRIOR; market Mkt-RF + RF. Sharpe >= comparison + 0.05 and > market; worst drawdown no deeper; gain
  > 0 in 1963-08..1989-08 and 1989-09..2015-09. Info: strict corner, cheap-only, profitable-only, cheap-unprofitable,
  expensive-profitable, all big.
  Window (only if the gate passes): QVAL buy and hold vs SPMO, as pre-registered.

  .venv/bin/python research/round33.py run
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
GATE, HALVES = ("1963-08", "2015-09"), [("1963-08", "1989-08"), ("1989-09", "2015-09")]
F32 = FR / "32_Portfolios_ME_BEME_OP_2x4x4.csv"


def big(cols, bms, ops):
    """Big-company columns for the given B/M and OP quartiles (1 = lowest)."""
    return [cols[16 + (b - 1) * 4 + (o - 1)] for b in bms for o in ops]


def gate():
    rets = read_monthly(F32, "Average Value Weighted Returns -- Monthly")
    caps = read_raw(F32, "Number of Firms in Portfolios") * read_raw(F32, "Average Market Cap")
    cols = list(rets.columns)
    pri = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    rf = ff["RF"]
    groups = {"screen": big(cols, (3, 4), (3, 4)), "corner": big(cols, (4,), (4,)), "cheap_only": big(cols, (3, 4), (1, 2, 3, 4)),
              "profitable_only": big(cols, (1, 2, 3, 4), (3, 4)), "cheap_unprofitable": big(cols, (3, 4), (1, 2)),
              "expensive_profitable": big(cols, (1, 2), (3, 4)), "all_big": big(cols, (1, 2, 3, 4), (1, 2, 3, 4))}
    series = {n: combine(rets, caps, c) for n, c in groups.items()}
    series.update(comparison=pri["BIG HiPRIOR"], market=ff["Mkt-RF"] + ff["RF"])
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    series = {n: s.loc[a:z] for n, s in series.items()}
    assert all(s.notna().all() and len(s) == len(series["screen"]) for s in series.values()), "gaps in the gate data"
    full = {n: mstats(s, rf) for n, s in series.items()}
    halves = []
    for lo, hi in HALVES:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        h = {n: mstats(s.loc[lo:hi], rf) for n, s in series.items()}
        h["gain"] = h["screen"]["Sharpe"] - h["comparison"]["Sharpe"]
        halves.append({"span": [str(lo), str(hi)], **h})
    checks = {"sharpe>=comparison+0.05": full["screen"]["Sharpe"] >= full["comparison"]["Sharpe"] + 0.05,
              "sharpe>market": full["screen"]["Sharpe"] > full["market"]["Sharpe"],
              "dd_no_deeper": full["screen"]["Max drawdown"] >= full["comparison"]["Max drawdown"],
              "gain_both_halves": all(h["gain"] > 0 for h in halves)}
    n = read_raw(F32, "Number of Firms in Portfolios").loc[a:z]
    return {"full": full, "halves": halves, "checks": checks, "passes": all(checks.values()),
            "corr_screen_comparison": float(series["screen"].corr(series["comparison"])),
            "corr_screen_market": float(series["screen"].corr(series["market"])),
            "screen_firms_median": float(n[groups["screen"]].sum(axis=1).median()),
            "corner_firms_median": float(n[groups["corner"]].sum(axis=1).median())}


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g = o["gate"]
    lab = {"screen": "Big, cheap half and profitable half (4 of 32)", "comparison": "Large-cap momentum (BIG HiPRIOR)", "market": "Market",
           "corner": "Info: strict corner (cheapest and most profitable quartiles)", "cheap_only": "Info: big, cheap half (any profitability)",
           "profitable_only": "Info: big, profitable half (any price)", "cheap_unprofitable": "Info: big, cheap but less profitable",
           "expensive_profitable": "Info: big, profitable but expensive", "all_big": "Info: all big companies"}
    order = ["screen", "comparison", "market", "corner", "cheap_only", "profitable_only", "cheap_unprofitable", "expensive_profitable", "all_big"]
    lines = ["# Round 33: cheap and profitable large companies", "",
             f"## Gate, 1963-08 to 2015-09 (monthly, Ken French, before costs): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    lines += [f"| {lab[n]} | {pct(g['full'][n]['CAGR'])} | {g['full'][n]['Sharpe']:.2f} | {pct(g['full'][n]['Volatility'])} | {pct(g['full'][n]['Max drawdown'])} |" for n in order]
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: screen {h['screen']['Sharpe']:.2f} vs momentum {h['comparison']['Sharpe']:.2f} "
                     f"(gain {h['gain']:+.2f}), market {h['market']['Sharpe']:.2f}, cheap-only {h['cheap_only']['Sharpe']:.2f}, "
                     f"profitable-only {h['profitable_only']['Sharpe']:.2f}" for h in g["halves"]]
    lines += [f"- Firms (median): screen {g['screen_firms_median']:.0f}, strict corner {g['corner_firms_median']:.0f}; correlation with "
              f"momentum {g['corr_screen_comparison']:.2f}, with the market {g['corr_screen_market']:.2f}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), "",
              "## Window: " + ("to be run" if g["passes"] else "not run (the gate failed, as pre-registered)"), "",
              f"**Overall: {'gate passed' if g['passes'] else 'does not pass'}**"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    g = gate()
    out = {"round": 33, "gate": g, "window": None, "passes": False}
    (RESULTS / "round33.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round33.md").write_text(report(out))
    print(report(out))
