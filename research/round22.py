"""Round 22 (2026-10-02, one-off lab round the user asked for): small-cap momentum held on its own, gated on Ken French's
international data because the US 1927-2015 numbers were already seen in rounds 16 and 21 (journey/journey.yaml,
"Round 22 pre-registered").

  Gate (monthly, value-weighted, USD, before costs; 6 portfolios on size and prior 12-2 return):
    Developed ex-US 1990-11..2015-09: SMALL HiPRIOR Sharpe >= BIG HiPRIOR + 0.05 and > region market; worst drawdown no
    deeper; Sharpe gain > 0 in 1990-11..2003-04 and 2003-05..2015-09.
    Emerging markets 1990-01..2015-09: SMALL HiPRIOR Sharpe > BIG HiPRIOR.
  Window (daily 2015-10-13..2026-09-29), only if the gate passes: DWAS buy and hold vs SPMO (frozen round 5 closes).
  Sharpe >= SPMO + 0.05 and worst drawdown no deeper, again through 2025. Info: XSMO from 2019-06-24, IWM, SPY.

  .venv/bin/python research/round22.py run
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
VW = "Average Value Weighted Returns -- Monthly"
REGIONS = {
    "developed": {"label": "Developed ex-US", "ports": "Developed_ex_US_6_Portfolios_ME_Prior_12_2.csv",
                  "factors": "Developed_ex_US_3_Factors.csv", "span": ("1990-11", "2015-09"),
                  "halves": [("1990-11", "2003-04"), ("2003-05", "2015-09")]},
    "emerging": {"label": "Emerging markets", "ports": "Emerging_Markets_6_Portfolios_ME_Prior_12_2.csv",
                 "factors": "Emerging_5_Factors.csv", "span": ("1990-01", "2015-09"), "halves": []},
}
WINDOW, XSMO_FROM = ("2015-10-13", "2026-09-29"), "2019-06-24"
SCREEN, INFO_ETFS = "DWAS", ["XSMO", "IWM", "SPY"]
US_R16 = {"small_mom": {"CAGR": 0.172, "Sharpe": 0.62, "Max drawdown": -0.826},
          "big_mom": {"CAGR": 0.133, "Sharpe": 0.57, "Max drawdown": -0.772}}


def region(cfg):
    p = read_monthly(FR / cfg["ports"], VW)
    ff = read_monthly(FR / cfg["factors"], "Mkt-RF")
    a, z = (pd.Period(x, "M") for x in cfg["span"])
    s = {"small_mom": p["SMALL HiPRIOR"], "big_mom": p["BIG HiPRIOR"], "market": ff["Mkt-RF"] + ff["RF"],
         "small_market": p[["SMALL LoPRIOR", "ME1 PRIOR2", "SMALL HiPRIOR"]].mean(axis=1)}
    s = {n: x.loc[a:z] for n, x in s.items()}
    rf = ff["RF"]
    assert all(x.notna().all() and len(x) == len(s["small_mom"]) for x in s.values()), "gaps in " + cfg["label"]
    out = {"full": {n: mstats(x, rf) for n, x in s.items()}, "months": len(s["small_mom"]),
           "corr": float(s["small_mom"].corr(s["big_mom"])), "halves": []}
    for lo, hi in cfg["halves"]:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        h = {n: mstats(x.loc[lo:hi], rf) for n, x in s.items()}
        out["halves"].append({"span": [str(lo), str(hi)], **h, "gain": h["small_mom"]["Sharpe"] - h["big_mom"]["Sharpe"]})
    return out


def gate():
    res = {k: region(c) for k, c in REGIONS.items()}
    d, e = res["developed"]["full"], res["emerging"]["full"]
    checks = {"dev_sharpe>=big+0.05": d["small_mom"]["Sharpe"] >= d["big_mom"]["Sharpe"] + 0.05,
              "dev_sharpe>market": d["small_mom"]["Sharpe"] > d["market"]["Sharpe"],
              "dev_dd_no_deeper": d["small_mom"]["Max drawdown"] >= d["big_mom"]["Max drawdown"],
              "dev_gain_both_halves": all(h["gain"] > 0 for h in res["developed"]["halves"]),
              "em_sharpe>big": e["small_mom"]["Sharpe"] > e["big_mom"]["Sharpe"]}
    return {"regions": res, "checks": checks, "passes": all(checks.values())}


def fetch():
    import yfinance as yf
    tick = [SCREEN] + INFO_ETFS
    px = yf.download(tick, start="2015-09-01", end="2026-09-30", auto_adjust=True, progress=False)["Close"]
    pd.to_pickle({"etfs": px[tick], "note": "yfinance auto_adjust closes, downloaded 2026-10-02 for round 22"},
                 D / "round22_etfs.pkl")
    return px[tick]


def window():
    path = D / "round22_etfs.pkl"
    E = pd.read_pickle(path)["etfs"] if path.exists() else fetch()
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    a, z = WINDOW
    spmo = F["SPMO"].loc[a:z].dropna()
    days = E[SCREEN].loc[a:z].dropna().index.intersection(spmo.index)
    curves = {t: E[t].reindex(days) for t in [SCREEN, "IWM", "SPY"]}
    curves["SPMO"] = spmo.reindex(days)
    res = {p: {t: R5.stats(c.loc[:R5.CUT] if p == "to_2025" else c, rf) for t, c in curves.items()} for p in ("full", "to_2025")}
    checks = {}
    for p in ("full", "to_2025"):
        s, b = res[p][SCREEN], res[p]["SPMO"]
        checks.update({f"{p}_sharpe>=spmo+0.05": s["Sharpe"] >= b["Sharpe"] + 0.05,
                       f"{p}_dd_no_deeper": s["Max drawdown"] >= b["Max drawdown"]})
    xd = E["XSMO"].loc[XSMO_FROM:z].dropna().index.intersection(spmo.index)
    xsmo = {t: R5.stats(c.reindex(xd), rf) for t, c in (("XSMO", E["XSMO"]), ("SPMO", spmo), (SCREEN, E[SCREEN]))}
    r = {t: c.pct_change().dropna() for t, c in curves.items()}
    return {"stats": res, "checks": checks, "passes": all(checks.values()), "first_day": str(days[0].date()),
            "corr_screen_spmo": float(r[SCREEN].corr(r["SPMO"])), "xsmo_since_2019": xsmo}


def cmd_run():
    g = gate()
    out = {"round": 22, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window()
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round22.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round22.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    row = lambda lab, x: f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 22: small-cap momentum on its own (gated on international data)", "",
             f"## Gate (monthly, Ken French, US dollars, before trading costs): {'PASSES' if g['passes'] else 'fails'}", ""]
    for k, cfg in REGIONS.items():
        r = g["regions"][k]
        lines += [f"### {cfg['label']}, {cfg['span'][0]} to {cfg['span'][1]} ({r['months']} months)", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for n, lab in (("small_mom", "Small-cap momentum (SMALL HiPRIOR)"), ("big_mom", "Large-cap momentum (BIG HiPRIOR)"),
                       ("market", "Region market"), ("small_market", "Info: small-cap market (mean of the 3 SMALL portfolios)")):
            lines.append(row(lab, r["full"][n]))
        lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: small-cap momentum Sharpe {h['small_mom']['Sharpe']:.2f} vs "
                         f"large-cap {h['big_mom']['Sharpe']:.2f} (gain {h['gain']:+.2f})" for h in r["halves"]]
        lines += [f"- Correlation of small-cap with large-cap momentum: {r['corr']:.2f}", ""]
    u = US_R16
    lines += [f"- Info, US 1927-07 to 2015-09 (already seen in round 16): small-cap momentum {pct(u['small_mom']['CAGR'])}, "
              f"Sharpe {u['small_mom']['Sharpe']:.2f}, worst drawdown {pct(u['small_mom']['Max drawdown'])}; large-cap "
              f"{pct(u['big_mom']['CAGR'])}, {u['big_mom']['Sharpe']:.2f}, {pct(u['big_mom']['Max drawdown'])}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, {w['first_day']} to 2026-09-29 (daily, buy and hold, fees included): "
                  f"{'PASSES' if w['passes'] else 'fails'}", "",
                  "| Fund | CAGR | Sharpe | Volatility | Worst drawdown | Through 2025: Sharpe |", "|---|---|---|---|---|---|"]
        for t in ["SPMO", SCREEN, "IWM", "SPY"]:
            x, y = w["stats"]["full"][t], w["stats"]["to_2025"][t]
            lines.append(f"| {t}{' (info)' if t in INFO_ETFS else ''} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | "
                         f"{pct(x['Volatility'])} | {pct(x['Max drawdown'])} | {y['Sharpe']:.2f} |")
        xs = w["xsmo_since_2019"]
        lines += ["", f"- Info, {XSMO_FROM} on (XSMO's S&P 600 Momentum period): XSMO {pct(xs['XSMO']['CAGR'])} / "
                  f"{xs['XSMO']['Sharpe']:.2f}, SPMO {pct(xs['SPMO']['CAGR'])} / {xs['SPMO']['Sharpe']:.2f}, "
                  f"{SCREEN} {pct(xs[SCREEN]['CAGR'])} / {xs[SCREEN]['Sharpe']:.2f}",
                  f"- Daily return correlation of {SCREEN} with SPMO: {w['corr_screen_spmo']:.2f}",
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
