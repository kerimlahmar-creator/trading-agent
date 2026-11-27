"""Round 25 (2026-10-02, one-off lab round the user picked from a brainstorm): momentum from November to April, T-bills
from May to October ("sell in May"; journey/journey.yaml, "Round 25 pre-registered").

Switches at April's last close and October's last close, 0.15% per side on the whole portfolio each time (0.3% per
switch). Comparison: momentum held all year.
  Gate (monthly, Ken French): momentum BIG HiPRIOR, T-bills RF.
    US 1927-07..2015-09: Sharpe >= all-year + 0.05; worst drawdown no deeper; gain > 0 in 1927-69 and 1970-2015;
    gain > 0 in 1999-01..2015-09 (after Bouman & Jacobsen's sample).
    Developed ex-US 1990-11..2015-09: gain > 0.
    Info: the same rule on the US market; emerging markets; average monthly excess returns by season.
  Window (daily 2015-10-13..2026-09-29), only if the gate passes: SPMO Nov-Apr, T-bills May-Oct; schedule k = 1..5
  switches at the close of the (k-1)th trading day of May and November. Median Sharpe >= SPMO + 0.05, higher on >= 4 of
  5 schedules, median worst drawdown no deeper, all again through 2025.

  .venv/bin/python research/round25.py run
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
WINTER = (11, 12, 1, 2, 3, 4)
US = ("1927-07", "2015-09")
HALVES = [("1927-07", "1969-12"), ("1970-01", "2015-09")]
POST = ("1999-01", "2015-09")
DEV, EM = ("1990-11", "2015-09"), ("1990-01", "2015-09")
WINDOW = ("2015-10-13", "2026-09-29")
VW = "Average Value Weighted Returns -- Monthly"


def seasonal(risky, rf):
    """Monthly returns of `risky` in Nov-Apr and T-bills in May-Oct, 0.3% charged in each switch month."""
    idx = risky.index
    winter = pd.Series(np.isin(idx.month, WINTER), index=idx)
    switch = winter.astype(int).diff().abs().fillna(0.0)
    return risky.where(winter, rf.reindex(idx)) - 2 * COST * switch


def span(x, a, z):
    return x.loc[pd.Period(a, "M"):pd.Period(z, "M")]


def pair(risky, rf, a, z):
    r = span(risky, a, z)
    assert r.notna().all(), "gaps in the gate data"
    return {"all_year": r, "nov_apr": seasonal(r, rf)}


def compare(series, rf, a, z):
    out = {n: mstats(span(x, a, z), rf) for n, x in series.items()}
    out["gain"] = out["nov_apr"]["Sharpe"] - out["all_year"]["Sharpe"]
    return out


def by_season(r, rf, a, z):
    x = span(r, a, z) - rf.reindex(span(r, a, z).index)
    w = np.isin(x.index.month, WINTER)
    return {"nov_apr": float(x[w].mean()), "may_oct": float(x[~w].mean())}


def gate():
    pri = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", VW)["BIG HiPRIOR"]
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    rf, mkt = ff["RF"], ff["Mkt-RF"] + ff["RF"]
    dev = read_monthly(FR / "Developed_ex_US_6_Portfolios_ME_Prior_12_2.csv", VW)["BIG HiPRIOR"]
    drf = read_monthly(FR / "Developed_ex_US_3_Factors.csv", "Mkt-RF")["RF"]
    em = read_monthly(FR / "Emerging_Markets_6_Portfolios_ME_Prior_12_2.csv", VW)["BIG HiPRIOR"]
    erf = read_monthly(FR / "Emerging_5_Factors.csv", "Mkt-RF")["RF"]

    us = pair(pri, rf, *US)
    full = compare(us, rf, *US)
    halves = [{"span": [a, z], **compare(us, rf, a, z), "season": by_season(pri, rf, a, z)} for a, z in HALVES]
    post = {"span": list(POST), **compare(us, rf, *POST), "season": by_season(pri, rf, *POST)}
    dv = compare(pair(dev, drf, *DEV), drf, *DEV)
    dv["season"] = by_season(dev, drf, *DEV)
    em_ = compare(pair(em, erf, *EM), erf, *EM)
    em_["season"] = by_season(em, erf, *EM)
    mk = compare(pair(mkt, rf, *US), rf, *US)
    mk["season"] = by_season(mkt, rf, *US)
    checks = {"sharpe>=all_year+0.05": full["nov_apr"]["Sharpe"] >= full["all_year"]["Sharpe"] + 0.05,
              "dd_no_deeper": full["nov_apr"]["Max drawdown"] >= full["all_year"]["Max drawdown"],
              "gain_both_halves": all(h["gain"] > 0 for h in halves),
              "gain_after_1998": post["gain"] > 0,
              "gain_developed_ex_us": dv["gain"] > 0}
    return {"us": full, "halves": halves, "post": post, "developed": dv, "emerging": em_, "market": mk,
            "checks": checks, "passes": all(checks.values())}


def season_block(px, rf, k, start=WINDOW[0], end=WINDOW[1]):
    """Equity of `px` from November to April, T-bills from May to October; switches at the close of the (k-1)th
    trading day of May and November, 0.3% each."""
    idx = px.loc[start:end].dropna().index
    rr = px.reindex(idx).pct_change().fillna(0.0).to_numpy()
    rs = rf.reindex(idx).fillna(0.0).to_numpy()
    pos = pd.Series(np.arange(len(idx)), index=idx)
    last = pos.groupby([idx.year, idx.month]).max()
    events = {}
    for (y, m), p in last.items():
        if m in (4, 10) and int(p) + k - 1 < len(idx):
            events[int(p) + k - 1] = (m == 10)          # after October's switch: hold the fund
    state = idx[0].month in WINTER
    v, out, tbill_days = 100_000.0, [], 0
    for t in range(len(idx)):
        if t > 0:
            v *= 1 + (rr[t] if state else rs[t])
            tbill_days += int(not state)
        if t in events and events[t] != state:
            v *= 1 - 2 * COST
            state = events[t]
        out.append(v)
    return pd.Series(out, index=idx), tbill_days


def window():
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    spmo = F["SPMO"].dropna()
    curves, tdays = [], []
    for k in R5.DAYS:
        c, d = season_block(F["SPMO"], rf, k)
        curves.append(c)
        tdays.append(d)
    j = R5.judge(curves, spmo, rf, [[k] for k in R5.DAYS])
    gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
    checks = {f"{p}_{c}": ok for p in ("full", "to_2025") for c, ok in
              (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4),
               ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
    return {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": checks, "passes": all(checks.values()),
            "spmo": R5.stats(spmo.loc[WINDOW[0]:WINDOW[1]], rf), "spmo_to_2025": R5.stats(spmo.loc[WINDOW[0]:R5.CUT], rf),
            "tbill_days": tdays}


def cmd_run():
    g = gate()
    out = {"round": 25, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window()
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round25.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round25.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    row = lambda lab, x: f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |"  # noqa: E731
    sea = lambda s: f"avg monthly excess return Nov-Apr {s['nov_apr']:+.2%}, May-Oct {s['may_oct']:+.2%}"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 25: momentum from November to April only (sell in May)", "",
             f"## Gate (monthly, Ken French, 0.3% per switch): {'PASSES' if g['passes'] else 'fails'}", "",
             "| US, 1927-07 to 2015-09 | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|",
             row("Momentum all year (BIG HiPRIOR)", g["us"]["all_year"]), row("Momentum Nov-Apr, T-bills May-Oct", g["us"]["nov_apr"]),
             row("Info: market all year", g["market"]["all_year"]), row("Info: market Nov-Apr, T-bills May-Oct", g["market"]["nov_apr"]), ""]
    for h in g["halves"] + [g["post"]]:
        lines.append(f"- {h['span'][0]} to {h['span'][1]}: Nov-Apr Sharpe {h['nov_apr']['Sharpe']:.2f} vs all year "
                     f"{h['all_year']['Sharpe']:.2f} (gain {h['gain']:+.2f}); momentum {sea(h['season'])}")
    lines.append(f"- Info, US market 1927-2015: {sea(g['market']['season'])}")
    for lab, r, sp in (("Developed ex-US", g["developed"], DEV), ("Info: emerging markets", g["emerging"], EM)):
        lines.append(f"- {lab} {sp[0]} to {sp[1]}: Nov-Apr {pct(r['nov_apr']['CAGR'])}, Sharpe {r['nov_apr']['Sharpe']:.2f}, "
                     f"drawdown {pct(r['nov_apr']['Max drawdown'])} vs all year {pct(r['all_year']['CAGR'])}, "
                     f"{r['all_year']['Sharpe']:.2f}, {pct(r['all_year']['Max drawdown'])} (gain {r['gain']:+.2f}); {sea(r['season'])}")
    lines += ["- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29 (daily, SPMO): {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|",
                  row("SPMO all year", w["spmo"]), row("SPMO Nov-Apr, T-bills May-Oct (median of 5 schedules)", w["median"]["full"]), "",
                  f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules; days in T-bills {w['tbill_days']}",
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
