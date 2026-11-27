"""Round 15 (2026-10-02, nightly lab, extra run): factor momentum on momentum (journey/journey.yaml, "Round 15
pre-registered").

Hold the momentum winners while their past-12-month total return beats the market's; otherwise hold the market. 0.15%
per side on the whole portfolio when switching. Comparison: the winners held all the time.
  Gate (monthly 1927-07..2015-09, Ken French): winners = Hi PRIOR (value-weighted top decile), market = Mkt-RF + RF,
  decided on the last month's close (winners until 12 months of history exist). Sharpe >= always-momentum + 0.05,
  worst drawdown no deeper, Sharpe gain > 0 in 1927-69 and 1970-2015.
  Window (daily 2015-10-13..2026-09-29), only if the gate passes: SPMO vs SPY over their last 252 trading days on
  trading day k = 1..5 (SPMO until it has 252 days), switch at the next close. Median Sharpe >= SPMO + 0.05, higher on
  >= 4 of 5 schedules, median worst drawdown no deeper, all again through 2025.

  .venv/bin/python research/round15.py run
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
from round14 import spans  # noqa: E402
from strategy import month_day  # noqa: E402

FR, RESULTS = HERE / "data" / "french", R1.RESULTS
COST = 0.0015
GATE = ("1927-07", "2015-09")
HALVES = [("1927-07", "1969-12"), ("1970-01", "2015-09")]
WINDOW = ("2015-10-13", "2026-09-29")


def gate():
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    dec = read_monthly(FR / "10_Portfolios_Prior_12_2.csv", "Value Weight Returns -- Monthly")["Hi PRIOR"]
    mkt, rf = (ff["Mkt-RF"] + ff["RF"]).reindex(dec.index), ff["RF"]
    c12 = lambda x: (1 + x).rolling(12, min_periods=12).apply(np.prod, raw=True) - 1  # noqa: E731
    gap = (c12(dec) - c12(mkt)).shift(1)                              # decided on the last month's close
    out_mkt = (gap <= 0) & gap.notna()                                # winners until 12 months of history exist
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    idx = dec.loc[a:z].index
    inm, mom, mk = out_mkt.reindex(idx), dec.reindex(idx), mkt.reindex(idx)
    switch = inm.astype(int).diff().abs().fillna(0.0)
    cand = mk.where(inm, mom) - 2 * COST * switch
    full = {"candidate": mstats(cand, rf), "momentum": mstats(mom, rf), "market": mstats(mk, rf)}
    halves = []
    for lo, hi in HALVES:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        h = {n: mstats(x.loc[lo:hi], rf) for n, x in (("candidate", cand), ("momentum", mom), ("market", mk))}
        h["gain"] = h["candidate"]["Sharpe"] - h["momentum"]["Sharpe"]
        halves.append({"span": [str(lo), str(hi)], **h})
    checks = {"sharpe>=momentum+0.05": full["candidate"]["Sharpe"] >= full["momentum"]["Sharpe"] + 0.05,
              "dd_no_deeper": full["candidate"]["Max drawdown"] >= full["momentum"]["Max drawdown"],
              "gain_both_halves": all(h["gain"] > 0 for h in halves)}
    info = {"market_months": int(inm.sum()), "months": len(idx), "switches": int(switch.sum()),
            "in_market_mean_monthly": {"momentum": float(mom[inm].mean()), "market": float(mk[inm].mean())},
            "in_momentum_mean_monthly": {"momentum": float(mom[~inm].mean()), "market": float(mk[~inm].mean())},
            "longest_market_spans": sorted(spans(inm[inm].index), key=lambda s: -len(pd.period_range(*s.split("..") , freq="M")))[:8]}
    return {"full": full, "halves": halves, "checks": checks, "passes": all(checks.values()), "info": info}


def switcher(win, mkt, k, start=WINDOW[0]):
    """Equity of SPMO, or SPY while SPMO's 252-day return trails SPY's; decided on trading day k, switched next close."""
    idx = win.dropna().index
    mkt, win = mkt.reindex(idx).ffill(), win.reindex(idx)
    rw, rm = win.pct_change().to_numpy(), mkt.pct_change().to_numpy()
    gap = ((win / win.shift(252)) - (mkt / mkt.shift(252))).to_numpy()
    md = month_day(idx)
    i0 = idx.searchsorted(pd.Timestamp(start))
    state = False                                     # False = SPMO, True = SPY
    for t in range(i0 - 1, -1, -1):
        if md[t] == k and np.isfinite(gap[t]):
            state = bool(gap[t] <= 0)
            break
    v, nxt, out, mkt_days = 100_000.0, None, [], 0
    for t in range(i0, len(idx)):
        if t > i0:
            v *= 1 + (rm[t] if state else rw[t])
            mkt_days += state
        if nxt is not None:
            if nxt != state:
                v *= 1 - 2 * COST
            state, nxt = nxt, None
        out.append(v)
        if md[t] == k and np.isfinite(gap[t]):
            nxt = bool(gap[t] <= 0)
    return pd.Series(out, index=idx[i0:]), mkt_days


def window():
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    spmo = F["SPMO"].dropna()
    curves, days = [], []
    for k in R5.DAYS:
        c, d = switcher(F["SPMO"], F["SPY"], k)
        curves.append(c.loc[:WINDOW[1]])
        days.append(d)
    j = R5.judge(curves, spmo, rf, [[k] for k in R5.DAYS])
    gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
    checks = {f"{p}_{c}": ok for p in ("full", "to_2025") for c, ok in
              (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
    return {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": checks, "passes": all(checks.values()),
            "spmo": R5.stats(spmo.loc[WINDOW[0]:WINDOW[1]], rf), "spy": R5.stats(F["SPY"].loc[WINDOW[0]:WINDOW[1]], rf), "market_days": days}


def cmd_run():
    g = gate()
    out = {"round": 15, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window()
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round15.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round15.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w, i = o["gate"], o["window"], o["gate"]["info"]
    lines = ["# Round 15: hold momentum only while it is beating the market", "",
             f"## Gate, 1927-07 to 2015-09 (monthly, Ken French): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("candidate", "Momentum, market while momentum trails it"), ("momentum", "Momentum decile always"), ("market", "Market (info)")):
        x = g["full"][n]
        lines.append(f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |")
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: Sharpe {h['candidate']['Sharpe']:.2f} vs momentum {h['momentum']['Sharpe']:.2f} "
                     f"(gain {h['gain']:+.2f}); market {h['market']['Sharpe']:.2f}" for h in g["halves"]]
    lines += [f"- Months in the market: {i['market_months']} of {i['months']} ({i['switches']} switches); longest spells: " + ", ".join(i["longest_market_spans"]),
              f"- Average monthly return while in the market: momentum {pct(i['in_market_mean_monthly']['momentum'])}, market "
              f"{pct(i['in_market_mean_monthly']['market'])}; while in momentum: momentum {pct(i['in_momentum_mean_monthly']['momentum'])}, "
              f"market {pct(i['in_momentum_mean_monthly']['market'])}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("SPY (info)", w["spy"]), ("SPMO, SPY while SPMO trails (median of 5 schedules)", w["median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Days in SPY by schedule: {w['market_days']}", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 "
                  f"{w['gap']['to_2025']:+.2f}); higher on {w['tests']['full']['sharpe_wins']} of 5 schedules",
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
