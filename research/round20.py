"""Round 20 (2026-10-02, nightly lab, second extra run): hold the market instead of momentum in January
(journey/journey.yaml, "Round 20 pre-registered").

Winners February to December, the market in January; switching at December's last close and January's last close,
0.15% per side on the whole portfolio each time. Comparison: the winners held all year.
  Gate (monthly 1927-07..2015-09, Ken French): winners Hi PRIOR (value-weighted top decile), market Mkt-RF + RF.
  Sharpe >= always-momentum + 0.05, worst drawdown no deeper, Sharpe gain > 0 in 1927-69 and 1970-2015.
  Window (daily 2015-10-13..2026-09-29), only if the gate passes: SPMO, SPY in the January block; schedule k = 1..5
  shifts the block later by k-1 trading days. Median Sharpe >= SPMO + 0.05, higher on >= 4 of 5 schedules, median worst
  drawdown no deeper, all again through 2025.

  .venv/bin/python research/round20.py run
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

FR, RESULTS = HERE / "data" / "french", R1.RESULTS
COST = 0.0015
GATE = ("1927-07", "2015-09")
HALVES = [("1927-07", "1969-12"), ("1970-01", "2015-09")]
WINDOW = ("2015-10-13", "2026-09-29")


def gate():
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    dec = read_monthly(FR / "10_Portfolios_Prior_12_2.csv", "Value Weight Returns -- Monthly")["Hi PRIOR"]
    mkt, rf = ff["Mkt-RF"] + ff["RF"], ff["RF"]
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    idx = dec.loc[a:z].index
    mom, mk = dec.reindex(idx), mkt.reindex(idx)
    jan = pd.Series(idx.month == 1, index=idx)
    switch = jan.astype(int).diff().abs().fillna(0.0)
    cand = mk.where(jan, mom) - 2 * COST * switch
    full = {"candidate": mstats(cand, rf), "momentum": mstats(mom, rf), "market": mstats(mk, rf)}
    halves = []
    for lo, hi in HALVES:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        h = {n: mstats(x.loc[lo:hi], rf) for n, x in (("candidate", cand), ("momentum", mom), ("market", mk))}
        h["gain"] = h["candidate"]["Sharpe"] - h["momentum"]["Sharpe"]
        sl = slice(lo, hi)
        h["avg"] = {m: {"momentum": float(mom.loc[sl][mom.loc[sl].index.month == mm].mean()),
                        "market": float(mk.loc[sl][mk.loc[sl].index.month == mm].mean())} for m, mm in (("january", 1), ("december", 12))}
        h["jan_momentum_beats_market"] = float((mom.loc[sl][jan.loc[sl]] > mk.loc[sl][jan.loc[sl]]).mean())
        halves.append({"span": [str(lo), str(hi)], **h})
    checks = {"sharpe>=momentum+0.05": full["candidate"]["Sharpe"] >= full["momentum"]["Sharpe"] + 0.05,
              "dd_no_deeper": full["candidate"]["Max drawdown"] >= full["momentum"]["Max drawdown"],
              "gain_both_halves": all(h["gain"] > 0 for h in halves)}
    return {"full": full, "halves": halves, "checks": checks, "passes": all(checks.values()), "januaries": int(jan.sum())}


def january_block(win, mkt, k, start=WINDOW[0], end=WINDOW[1]):
    """Equity of SPMO with SPY from the close of the (k-1)th trading day of January to that of February."""
    idx = win.loc[start:end].dropna().index
    rw = win.reindex(idx).pct_change().fillna(0.0).to_numpy()
    rm = mkt.reindex(idx).ffill().pct_change().fillna(0.0).to_numpy()
    pos = pd.Series(np.arange(len(idx)), index=idx)
    last = pos.groupby([idx.year, idx.month]).max()
    in_mkt, switches = np.zeros(len(idx), bool), set()
    for y in range(idx[0].year + 1, idx[-1].year + 1):
        if (y - 1, 12) not in last.index or (y, 1) not in last.index:
            continue
        s, e = int(last[(y - 1, 12)]) + k - 1, int(last[(y, 1)]) + k - 1
        if e >= len(idx):
            continue
        in_mkt[s + 1: e + 1] = True
        switches.update((s, e))
    v, out = 100_000.0, []
    for t in range(len(idx)):
        if t > 0:
            v *= 1 + (rm[t] if in_mkt[t] else rw[t])
        if t in switches:
            v *= 1 - 2 * COST
        out.append(v)
    return pd.Series(out, index=idx), int(in_mkt.sum())


def window():
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    spmo = F["SPMO"].dropna()
    curves, days = [], []
    for k in R5.DAYS:
        c, d = january_block(F["SPMO"], F["SPY"], k)
        curves.append(c)
        days.append(d)
    j = R5.judge(curves, spmo, rf, [[k] for k in R5.DAYS])
    gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
    checks = {f"{p}_{c}": ok for p in ("full", "to_2025") for c, ok in
              (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
    return {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": checks, "passes": all(checks.values()),
            "spmo": R5.stats(spmo.loc[WINDOW[0]:WINDOW[1]], rf), "market_days": days}


def cmd_run():
    g = gate()
    out = {"round": 20, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window()
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round20.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round20.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 20: hold the market instead of momentum in January", "",
             f"## Gate, 1927-07 to 2015-09 (monthly, Ken French): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("candidate", "Momentum, market in January"), ("momentum", "Momentum decile all year"), ("market", "Market (info)")):
        x = g["full"][n]
        lines.append(f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |")
    lines.append("")
    for h in g["halves"]:
        av = h["avg"]
        lines.append(f"- {h['span'][0]} to {h['span'][1]}: Sharpe {h['candidate']['Sharpe']:.2f} vs momentum {h['momentum']['Sharpe']:.2f} "
                     f"(gain {h['gain']:+.2f}). Average January: momentum {pct(av['january']['momentum'])}, market "
                     f"{pct(av['january']['market'])} (momentum ahead in {h['jan_momentum_beats_market']:.0%} of Januaries); "
                     f"December: momentum {pct(av['december']['momentum'])}, market {pct(av['december']['market'])}")
    lines += [f"- Januaries in the gate: {g['januaries']}; switching costs 0.6% a year",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("SPMO, SPY in January (median of 5 schedules)", w["median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Days in SPY by schedule: {w['market_days']}", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 "
                  f"{w['gap']['to_2025']:+.2f}); higher on {w['tests']['full']['sharpe_wins']} of 5 schedules",
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
