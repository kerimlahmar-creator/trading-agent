"""Round 21 (2026-10-02, one-off lab round the user asked for): the multibagger screen, small companies that are cheap
on cash flow, as a standalone portfolio (journey/journey.yaml, "Round 21 pre-registered").

  Gate (monthly 1951-07..2015-09, Ken French, before costs): screen SMALL HiCFP (6 portfolios ME x CF/P, value-weighted),
  comparison BIG HiPRIOR (6 portfolios ME x prior 12-2), market Mkt-RF + RF. Sharpe >= comparison + 0.05 and > market;
  worst drawdown no deeper than the comparison's; Sharpe gain > 0 in 1951-07..1983-08 and 1983-09..2015-09.
  Info: SMALL LoCFP (small and expensive on cash flow), SMALL LoPRIOR vs SMALL HiPRIOR.
  Window (daily 2017-07-03..2026-09-29), only if the gate passes: CALF buy and hold vs SPMO (frozen round 5 closes).
  Sharpe >= SPMO + 0.05 and worst drawdown no deeper, again through 2025. Info: IJS, IWM, SPY.

  .venv/bin/python research/round21.py run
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
GATE = ("1951-07", "2015-09")
HALVES = [("1951-07", "1983-08"), ("1983-09", "2015-09")]
WINDOW = ("2017-07-03", "2026-09-29")
SCREEN, INFO_ETFS = "CALF", ["IJS", "IWM", "SPY"]
VW = "Value Weight Average Returns -- Monthly"


def gate():
    cfp = read_monthly(FR / "6_Portfolios_ME_CFP_2x3.csv", VW)
    pri = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", "Average Value Weighted Returns -- Monthly")
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    rf = ff["RF"]
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    series = {"screen": cfp["SMALL HiCFP"], "comparison": pri["BIG HiPRIOR"], "market": ff["Mkt-RF"] + ff["RF"],
              "small_expensive": cfp["SMALL LoCFP"], "small_losers": pri["SMALL LoPRIOR"], "small_winners": pri["SMALL HiPRIOR"]}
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
    worst = {n: str(s.idxmin()) + f" {s.min():.1%}" for n, s in series.items() if n in ("screen", "comparison")}
    return {"full": full, "halves": halves, "checks": checks, "passes": all(checks.values()),
            "corr_screen_comparison": float(series["screen"].corr(series["comparison"])), "worst_month": worst,
            "months": len(series["screen"])}


def fetch():
    import yfinance as yf
    tick = [SCREEN] + INFO_ETFS
    px = yf.download(tick, start="2017-06-01", end="2026-09-30", auto_adjust=True, progress=False)["Close"]
    pd.to_pickle({"etfs": px[tick], "note": "yfinance auto_adjust closes, downloaded 2026-10-02 for round 21"},
                 D / "round21_etfs.pkl")
    return px[tick]


def window():
    path = D / "round21_etfs.pkl"
    E = pd.read_pickle(path)["etfs"] if path.exists() else fetch()
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    a, z = WINDOW
    curves = {t: E[t].loc[a:z].dropna() for t in E.columns}
    curves["SPMO"] = F["SPMO"].loc[a:z].dropna()
    days = curves[SCREEN].index.intersection(curves["SPMO"].index)
    curves = {t: c.reindex(days) for t, c in curves.items()}
    res = {p: {t: R5.stats(c.loc[:R5.CUT] if p == "to_2025" else c, rf) for t, c in curves.items()} for p in ("full", "to_2025")}
    checks = {}
    for p in ("full", "to_2025"):
        s, b = res[p][SCREEN], res[p]["SPMO"]
        checks.update({f"{p}_sharpe>=spmo+0.05": s["Sharpe"] >= b["Sharpe"] + 0.05,
                       f"{p}_dd_no_deeper": s["Max drawdown"] >= b["Max drawdown"]})
    r = {t: c.pct_change().dropna() for t, c in curves.items()}
    yearly = {t: {str(y): float(g.iloc[-1] / g.iloc[0] - 1) for y, g in c.groupby(c.index.year)} for t, c in curves.items()}
    return {"stats": res, "checks": checks, "passes": all(checks.values()), "days": len(days),
            "first_day": str(days[0].date()), "corr_screen_spmo": float(r[SCREEN].corr(r["SPMO"])), "yearly": yearly}


def cmd_run():
    g = gate()
    out = {"round": 21, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window()
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round21.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round21.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    row = lambda lab, x: f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |"  # noqa: E731
    lines = ["# Round 21: the multibagger screen (small companies cheap on cash flow)", "",
             f"## Gate, 1951-07 to 2015-09 (monthly, Ken French, before trading costs): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("screen", "Screen: small, top 30% cash flow/price (SMALL HiCFP)"),
                   ("comparison", "Large-cap momentum (BIG HiPRIOR, SPMO stand-in)"), ("market", "Market"),
                   ("small_expensive", "Info: small, bottom 30% cash flow/price (SMALL LoCFP)"),
                   ("small_losers", "Info: small recent losers (SMALL LoPRIOR)"),
                   ("small_winners", "Info: small recent winners (SMALL HiPRIOR)")):
        lines.append(row(lab, g["full"][n]))
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: screen Sharpe {h['screen']['Sharpe']:.2f} vs comparison "
                     f"{h['comparison']['Sharpe']:.2f} (gain {h['gain']:+.2f}), market {h['market']['Sharpe']:.2f}; small expensive "
                     f"{h['small_expensive']['Sharpe']:.2f}; small losers {h['small_losers']['Sharpe']:.2f} vs small winners "
                     f"{h['small_winners']['Sharpe']:.2f}" for h in g["halves"]]
    lines += [f"- {g['months']} months; correlation of the screen with the comparison {g['corr_screen_comparison']:.2f}; "
              f"worst month: screen {g['worst_month']['screen']}, comparison {g['worst_month']['comparison']}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2017-07 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, {w['first_day']} to 2026-09-29 (daily, buy and hold, fees included): "
                  f"{'PASSES' if w['passes'] else 'fails'}", "",
                  "| Fund | CAGR | Sharpe | Volatility | Worst drawdown | Through 2025: Sharpe |", "|---|---|---|---|---|---|"]
        for t in ["SPMO", SCREEN] + INFO_ETFS:
            x, y = w["stats"]["full"][t], w["stats"]["to_2025"][t]
            lab = t + (" (info)" if t in INFO_ETFS else "")
            lines.append(f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} | {y['Sharpe']:.2f} |")
        lines += ["", f"- Daily return correlation of {SCREEN} with SPMO: {w['corr_screen_spmo']:.2f}",
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
