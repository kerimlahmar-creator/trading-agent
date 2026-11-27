"""Round 26 (2026-10-02, one-off lab round the user picked from a brainstorm): highly profitable large companies held on
their own (journey/journey.yaml, "Round 26 pre-registered").

  Gate (monthly 1963-07..2015-09, Ken French, before costs): screen = BIG HiOP (6 portfolios on size and operating
  profitability, value-weighted), comparison BIG HiPRIOR, market Mkt-RF + RF. Sharpe >= comparison + 0.05 and > market;
  worst drawdown no deeper; Sharpe gain > 0 in 1963-07..1989-08 and 1989-09..2015-09. Info: BIG LoOP, ME2 OP2, SMALL HiOP.
  Window (daily 2015-10-13..2026-09-29), only if the gate passes: QUAL buy and hold vs SPMO (frozen round 5 closes).
  Sharpe >= SPMO + 0.05 and worst drawdown no deeper, again through 2025. Info: SPY.

  .venv/bin/python research/round26.py run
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
GATE = ("1963-07", "2015-09")
HALVES = [("1963-07", "1989-08"), ("1989-09", "2015-09")]
WINDOW = ("2015-10-13", "2026-09-29")
SCREEN, INFO_ETFS = "QUAL", ["SPY"]
VW = "Average Value Weighted Returns -- Monthly"
LABELS = {"screen": "Large, top 30% profitability (BIG HiOP)", "comparison": "Large-cap momentum (BIG HiPRIOR, SPMO stand-in)",
          "market": "Market", "big_lo": "Info: large, bottom 30% profitability (BIG LoOP)",
          "big_mid": "Info: large, middle 40% profitability (ME2 OP2)", "small_hi": "Info: small, top 30% profitability (SMALL HiOP)"}


def gate():
    op = read_monthly(FR / "6_Portfolios_ME_OP_2x3.csv", VW)
    pri = read_monthly(FR / "6_Portfolios_ME_Prior_12_2.csv", VW)
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    rf = ff["RF"]
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    series = {"screen": op["BIG HiOP"], "comparison": pri["BIG HiPRIOR"], "market": ff["Mkt-RF"] + ff["RF"],
              "big_lo": op["BIG LoOP"], "big_mid": op["ME2 OP2"], "small_hi": op["SMALL HiOP"]}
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
    return {"full": full, "halves": halves, "checks": checks, "passes": all(checks.values()), "drawdown_dates": dd,
            "corr_screen_comparison": float(series["screen"].corr(series["comparison"])),
            "corr_screen_market": float(series["screen"].corr(series["market"])), "months": len(series["screen"])}


def fetch():
    import yfinance as yf
    tick = [SCREEN] + INFO_ETFS
    px = yf.download(tick, start="2015-09-01", end="2026-09-30", auto_adjust=True, progress=False)["Close"]
    pd.to_pickle({"etfs": px[tick], "note": "yfinance auto_adjust closes, downloaded 2026-10-02 for round 26"},
                 D / "round26_etfs.pkl")
    return px[tick]


def window():
    path = D / "round26_etfs.pkl"
    E = pd.read_pickle(path)["etfs"] if path.exists() else fetch()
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
    r = {t: c.pct_change().dropna() for t, c in curves.items()}
    return {"stats": res, "checks": checks, "passes": all(checks.values()), "first_day": str(days[0].date()),
            "corr_screen_spmo": float(r[SCREEN].corr(r["SPMO"]))}


def cmd_run():
    g = gate()
    out = {"round": 26, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window()
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round26.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round26.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    row = lambda lab, x: f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 26: highly profitable large companies", "",
             f"## Gate, 1963-07 to 2015-09 (monthly, Ken French, before trading costs): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in LABELS.items():
        lines.append(row(lab, g["full"][n]))
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: screen Sharpe {h['screen']['Sharpe']:.2f} vs comparison "
                     f"{h['comparison']['Sharpe']:.2f} (gain {h['gain']:+.2f}), market {h['market']['Sharpe']:.2f}, large "
                     f"unprofitable {h['big_lo']['Sharpe']:.2f}" for h in g["halves"]]
    dd = g["drawdown_dates"]
    lines += [f"- {g['months']} months; correlation of the screen with momentum {g['corr_screen_comparison']:.2f}, with the "
              f"market {g['corr_screen_market']:.2f}",
              f"- Worst drawdown: screen {dd['screen']['peak']} to {dd['screen']['trough']}; comparison "
              f"{dd['comparison']['peak']} to {dd['comparison']['trough']}",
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
        lines += ["", f"- Daily return correlation of {SCREEN} with SPMO: {w['corr_screen_spmo']:.2f}",
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
