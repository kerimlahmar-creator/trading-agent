"""Round 24 (2026-10-02, one-off lab round the user picked from a brainstorm): recent spin-offs held on their own,
through CSD (journey/journey.yaml, "Round 24 pre-registered"). CSD tracked the Beacon Spin-off Index until 2016-05-20
and the S&P U.S. Spin-Off Index after.

  Gate (monthly 2007-01..2015-09): CSD month-end total returns (after fees) vs BIG HiPRIOR (Ken French, before costs) and
  the market. Sharpe >= comparison + 0.05 and > market; worst drawdown no deeper; Sharpe gain > 0 in 2007-01..2011-05
  and 2011-06..2015-09.
  Window (daily 2015-10-13..2026-09-29), only if the gate passes: CSD buy and hold vs SPMO (frozen round 5 closes).
  Sharpe >= SPMO + 0.05 and worst drawdown no deeper, again through 2025. Info: CSD from 2016-05-23, SPY, MDY.

  .venv/bin/python research/round24.py run
"""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import round1 as R1  # noqa: E402
import round5 as R5  # noqa: E402
from data import risk_free_daily  # noqa: E402
from round9 import read_monthly  # noqa: E402
from round10 import mstats  # noqa: E402

D, FR, RESULTS = HERE / "data", HERE / "data" / "french", R1.RESULTS
GATE = ("2007-01", "2015-09")
HALVES = [("2007-01", "2011-05"), ("2011-06", "2015-09")]
WINDOW, SP_INDEX_FROM = ("2015-10-13", "2026-09-29"), "2016-05-23"
SCREEN, INFO_ETFS = "CSD", ["SPY", "MDY"]
BIG_DAY = 0.10


def etfs():
    path = D / "round24_etfs.pkl"
    if path.exists():
        return pd.read_pickle(path)["etfs"]
    import yfinance as yf
    tick = [SCREEN] + INFO_ETFS
    px = yf.download(tick, start="2006-12-01", end="2026-09-30", auto_adjust=True, progress=False)["Close"][tick]
    pd.to_pickle({"etfs": px, "note": "yfinance auto_adjust closes, downloaded 2026-10-02 for round 24"}, path)
    return px


def big_days(E, a, z):
    """CSD daily moves over BIG_DAY in [a, z], with SPY's and MDY's moves the same day."""
    r = E.loc[a:z].pct_change()
    hit = r[r[SCREEN].abs() > BIG_DAY]
    return [{"date": str(d.date()), **{t: float(v) for t, v in row.items()}} for d, row in hit.iterrows()]


def gate(E):
    pri = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    rf = ff["RF"]
    m = E[SCREEN].dropna().resample("ME").last().pct_change()
    m.index = m.index.to_period("M")
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    series = {"screen": m, "comparison": pri["BIG HiPRIOR"], "market": ff["Mkt-RF"] + ff["RF"]}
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
    dd = {}
    for n in ("screen", "comparison"):
        eq = (1 + series[n]).cumprod()
        d = eq / eq.cummax().clip(lower=1.0) - 1
        t = d.idxmin()
        dd[n] = {"peak": str(eq.loc[:t].idxmax()), "trough": str(t)}
    daily = E[SCREEN].loc["2006-12-15":"2015-09-30"].dropna()
    unchanged = (daily.pct_change() == 0).groupby(daily.index.year).sum()
    return {"full": full, "halves": halves, "checks": checks, "passes": all(checks.values()), "drawdown_dates": dd,
            "corr_screen_comparison": float(series["screen"].corr(series["comparison"])),
            "corr_screen_market": float(series["screen"].corr(series["market"])), "months": len(series["screen"]),
            "unchanged_closes": {str(k): int(v) for k, v in unchanged.items()},
            "big_days": big_days(E, "2006-12-15", "2015-09-30")}


def window(E):
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    a, z = WINDOW
    spmo = F["SPMO"].loc[a:z].dropna()
    days = E[SCREEN].loc[a:z].dropna().index.intersection(spmo.index)
    curves = {t: E[t].reindex(days) for t in E.columns}
    curves["SPMO"] = spmo.reindex(days)
    res = {p: {t: R5.stats(c.loc[:R5.CUT] if p == "to_2025" else c, rf) for t, c in curves.items()} for p in ("full", "to_2025")}
    checks = {}
    for p in ("full", "to_2025"):
        s, b = res[p][SCREEN], res[p]["SPMO"]
        checks.update({f"{p}_sharpe>=spmo+0.05": s["Sharpe"] >= b["Sharpe"] + 0.05,
                       f"{p}_dd_no_deeper": s["Max drawdown"] >= b["Max drawdown"]})
    sp = days[days >= pd.Timestamp(SP_INDEX_FROM)]
    sp_index = {t: R5.stats(curves[t].reindex(sp), rf) for t in (SCREEN, "SPMO")}
    r = {t: c.pct_change().dropna() for t, c in curves.items()}
    return {"stats": res, "checks": checks, "passes": all(checks.values()), "first_day": str(days[0].date()),
            "corr_screen_spmo": float(r[SCREEN].corr(r["SPMO"])), "sp_index_period": sp_index,
            "big_days": big_days(E, a, z)}


def cmd_run():
    E = etfs()
    g = gate(E)
    out = {"round": 24, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window(E)
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round24.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round24.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    row = lambda lab, x: f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |"  # noqa: E731
    days = lambda b: "; ".join(f"{d['date']} CSD {d['CSD']:+.1%} (SPY {d['SPY']:+.1%}, MDY {d['MDY']:+.1%})" for d in b) or "none"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 24: recent spin-offs (CSD)", "",
             f"## Gate, 2007-01 to 2015-09 (monthly; CSD after fees, French before costs): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("screen", "Spin-offs: CSD (Beacon Spin-off Index)"),
                   ("comparison", "Large-cap momentum (BIG HiPRIOR, SPMO stand-in)"), ("market", "Market")):
        lines.append(row(lab, g["full"][n]))
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: CSD Sharpe {h['screen']['Sharpe']:.2f} vs comparison "
                     f"{h['comparison']['Sharpe']:.2f} (gain {h['gain']:+.2f}), market {h['market']['Sharpe']:.2f}" for h in g["halves"]]
    dd = g["drawdown_dates"]
    lines += [f"- {g['months']} months; correlation of CSD with momentum {g['corr_screen_comparison']:.2f}, with the market "
              f"{g['corr_screen_market']:.2f}",
              f"- Worst drawdown (month-ends): CSD {dd['screen']['peak']} to {dd['screen']['trough']}; comparison "
              f"{dd['comparison']['peak']} to {dd['comparison']['trough']}",
              "- Data checks: unchanged CSD closes by year " + ", ".join(f"{k}: {v}" for k, v in g["unchanged_closes"].items())
              + f"; daily moves over 10%: {days(g['big_days'])}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, {w['first_day']} to 2026-09-29 (daily, buy and hold, fees included): "
                  f"{'PASSES' if w['passes'] else 'fails'}", "",
                  "| Fund | CAGR | Sharpe | Volatility | Worst drawdown | Through 2025: Sharpe |", "|---|---|---|---|---|---|"]
        for t in ["SPMO", SCREEN] + INFO_ETFS:
            x, y = w["stats"]["full"][t], w["stats"]["to_2025"][t]
            lines.append(f"| {t}{' (info)' if t in INFO_ETFS else ''} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | "
                         f"{pct(x['Volatility'])} | {pct(x['Max drawdown'])} | {y['Sharpe']:.2f} |")
        sp = w["sp_index_period"]
        lines += ["", f"- Info, {SP_INDEX_FROM} on (S&P index period): CSD {pct(sp['CSD']['CAGR'])} / {sp['CSD']['Sharpe']:.2f}, "
                  f"SPMO {pct(sp['SPMO']['CAGR'])} / {sp['SPMO']['Sharpe']:.2f}",
                  f"- Daily return correlation of CSD with SPMO: {w['corr_screen_spmo']:.2f}; daily moves over 10%: {days(w['big_days'])}",
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
