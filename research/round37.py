"""Round 37 (2026-10-03, nightly lab): momentum scaled down when the VIX is high (journey/journey.yaml,
"Round 37 pre-registered").

At each decision day (the last trading day of the month; window: plus 0-4 trading days) set w = min(1, 20 / VIX close);
w applies from the next day's return, the rest earns T-bills; 0.15% x |change in w| at each decision.
Comparison: the same portfolio at 100%.
  Gate (daily Ken French Hi PRIOR, frozen gate_inputs.pkl; ^VIX), 1990-01..2015-09 on monthly Sharpe: Sharpe >= always
  + 0.05, worst drawdown no deeper, gain > 0 in 1990-2002 and 2003-2015. Info: before costs; market; realized-vol
  version (18% / 63-day realized vol of the same series, capped at 1).
  Window (daily 2015-10-13..2026-09-29), only if the gate passes: SPMO, five schedules, median Sharpe >= SPMO + 0.05,
  higher on >= 4 of 5, median worst drawdown no deeper, again through 2025.

  .venv/bin/python research/round37.py run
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
from council_gate import read_section, FROZEN, FACTORS_CSV  # noqa: E402
from data import risk_free_daily  # noqa: E402
from round10 import mstats  # noqa: E402

RESULTS, COST = R1.RESULTS, 0.0015
VIX_CSV = HERE / "data" / "round37_vix.csv"
GATE = ("1990-01-01", "2015-09-30")
HALVES = {"1990-2002": ("1990-01-01", "2002-12-31"), "2003-2015": ("2003-01-01", "2015-09-30")}
WINDOW = ("2015-10-13", "2026-09-29")


def vix():
    if not VIX_CSV.exists():
        import yfinance as yf
        v = yf.download("^VIX", start="1990-01-01", end="2026-10-01", progress=False, auto_adjust=False)["Close"]
        v = v.iloc[:, 0] if hasattr(v, "columns") else v
        v.to_csv(VIX_CSV, header=["VIX"])
    return pd.read_csv(VIX_CSV, index_col=0, parse_dates=True)["VIX"].dropna()


def decision_days(idx, k=0):
    """Position of the last trading day of each month, plus k trading days (still inside the sample)."""
    m = idx.to_period("M")
    last = np.flatnonzero(m[1:] != m[:-1])
    return np.minimum(last + k, len(idx) - 1)


def scaled(r, rf, signal, k=0, cost=COST):
    """signal: target w given at each date's close (before cap). Returns daily returns and mean weight."""
    pos = decision_days(r.index, k)
    w = pd.Series(np.nan, index=r.index)
    w.iloc[pos] = signal.reindex(r.index).iloc[pos].clip(upper=1.0).to_numpy()
    w = w.ffill().fillna(1.0)
    wa = w.shift(1).fillna(1.0)                 # applied to the next day's return
    out = wa * r + (1 - wa) * rf.reindex(r.index).fillna(0.0)
    change = w.diff().abs().fillna(0.0)         # trade at the decision close
    out = out - cost * change.shift(1).fillna(0.0) * 0   # costs charged below on the decision day's own return
    out = out - cost * change                  # change is nonzero only on decision days
    return out, float(wa.mean())


def monthly(r):
    return r.groupby(r.index.to_period("M")).apply(lambda x: (1 + x).prod() - 1)


def gate():
    G = pd.read_pickle(FROZEN)
    ff = read_section(FACTORS_CSV, "Mkt-RF")
    mom = G["mom_hi"].loc[GATE[0]:GATE[1]]
    rf_d = G["rf"].reindex(mom.index).fillna(0.0)
    mkt = (ff["Mkt-RF"] + ff["RF"]).reindex(mom.index)
    v = vix().reindex(mom.index).ffill()
    assert mom.notna().all() and mkt.notna().all() and v.notna().all(), "gaps in the gate data"
    sig_v = 20.0 / v
    realized = lambda r: (0.18 / (r.rolling(63, min_periods=63).std() * np.sqrt(252))).fillna(1.0)  # noqa: E731
    series = {"vix": scaled(mom, rf_d, sig_v)[0], "always": mom, "vix_before_costs": scaled(mom, rf_d, sig_v, cost=0.0)[0],
              "market_vix": scaled(mkt, rf_d, sig_v)[0], "market": mkt, "realized": scaled(mom, rf_d, realized(mom))[0]}
    avg_w = scaled(mom, rf_d, sig_v)[1]
    rf_m = monthly(rf_d)
    M = {n: monthly(x) for n, x in series.items()}
    full = {n: mstats(x, rf_m) for n, x in M.items()}
    sub = {}
    for lab, (a, z) in HALVES.items():
        a, z = pd.Period(a[:7], "M"), pd.Period(z[:7], "M")
        h = {n: mstats(M[n].loc[a:z], rf_m)["Sharpe"] for n in M}
        h["gain"] = h["vix"] - h["always"]
        sub[lab] = h
    checks = {"sharpe>=always+0.05": full["vix"]["Sharpe"] >= full["always"]["Sharpe"] + 0.05,
              "dd_no_deeper": full["vix"]["Max drawdown"] >= full["always"]["Max drawdown"],
              **{f"gain_{lab}": sub[lab]["gain"] > 0 for lab in HALVES}}
    return {"full": full, "sub": sub, "avg_weight": avg_w, "checks": checks, "passes": all(checks.values())}


def window():
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    spmo = F["SPMO"].dropna()
    v = vix()
    out = {}
    for lab, end in (("full", WINDOW[1]), ("to_2025", R5.CUT)):
        px = spmo.loc[WINDOW[0]:end]
        r = px.pct_change().dropna()
        sig = (20.0 / v.reindex(r.index).ffill())
        runs = []
        for k in range(5):
            c, _ = scaled(r, rf, sig, k)
            runs.append(R5.stats((1 + c).cumprod() * 100_000, rf))
        out[lab] = {"scaled": runs, "spmo": R5.stats(px, rf)}
    checks = {}
    for p, o in out.items():
        sh = [x["Sharpe"] for x in o["scaled"]]
        checks[f"{p}_median_sharpe>=spmo+0.05"] = float(np.median(sh)) >= o["spmo"]["Sharpe"] + 0.05
        checks[f"{p}_higher_on_4of5"] = sum(s > o["spmo"]["Sharpe"] for s in sh) >= 4
        checks[f"{p}_dd_no_deeper"] = float(np.median([x["Max drawdown"] for x in o["scaled"]])) >= o["spmo"]["Max drawdown"]
    return {"stats": out, "checks": checks, "passes": all(checks.values())}


def cmd_run():
    g = gate()
    out = {"round": 37, "gate": g, "window": window() if g["passes"] else None}
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round37.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round37.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 37: momentum scaled by the VIX", "",
             f"## Gate, 1990-01 to 2015-09 (Ken French daily Hi PRIOR, monthly Sharpe): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("vix", "Momentum x min(1, 20/VIX), T-bills for the rest (0.15% x weight change)"), ("always", "Momentum at 100% (comparison)"),
                   ("vix_before_costs", "VIX-scaled, before costs (info)"), ("realized", "Realized-vol target 18%/63d (info)"),
                   ("market_vix", "Market, VIX-scaled (info)"), ("market", "Market at 100% (info)")):
        m = g["full"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
    lines += ["", f"Average weight in momentum: {g['avg_weight']:.0%}", "",
              "| Period | VIX-scaled | 100% | Gain | Before costs | Realized | Market VIX | Market |", "|---|---|---|---|---|---|---|---|"]
    for lab, h in g["sub"].items():
        lines.append(f"| {lab} | {h['vix']:.2f} | {h['always']:.2f} | {h['gain']:+.2f} | {h['vix_before_costs']:.2f} | "
                     f"{h['realized']:.2f} | {h['market_vix']:.2f} | {h['market']:.2f} |")
    lines += ["", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Span | Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|---|"]
        for p, st in w["stats"].items():
            for i, m in enumerate(st["scaled"]):
                lines.append(f"| {p} | VIX-scaled SPMO, schedule {i + 1} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
            m = st["spmo"]
            lines.append(f"| {p} | SPMO | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
