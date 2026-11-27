"""Round 8 (2026-10-01): a trend-following sleeve next to the momentum core (journey/journey.yaml, "Round 8
pre-registered").

Sleeve: SPY, EFA, IEF, GLD, DBC, one-fifth each; on trading day k (1-5) each slot holds its ETF if the 12-month return
beats 12 months of T-bills, else T-bills; switches fill at the next close, 0.15% per side. Portfolio: 75% core + 25%
sleeve, rebalanced monthly (same day k). Comparisons: the core alone and 75% core + 25% IEF.
  Gate 2007-03..2015-09, core = Ken French top momentum decile: Sharpe >= core + 0.05 and > static mix; worst drawdown
  >= 5 pts shallower than the core's and no deeper than the static mix's.
  Window 2015-10..2026-09, core = SPMO: median Sharpe >= SPMO's, median worst drawdown >= 3 pts shallower, Sharpe >
  static mix.

  .venv/bin/python research/round8.py run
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
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
OUT = RESULTS / "round8"
COST, W, DAYS = 0.0015, 0.75, [1, 2, 3, 4, 5]
SLEEVE = ["SPY", "EFA", "IEF", "GLD", "DBC"]
GATE = ("2007-03-01", "2015-09-30")
WINDOW = ("2015-10-13", "2026-09-29")


def sleeve_returns(E, rf, k):
    """Daily returns of the trend sleeve (decision on trading day k, executed at the next close)."""
    px = E[SLEEVE].dropna()
    idx = px.index
    r = px.pct_change().fillna(0.0)
    rfd = rf.reindex(idx).fillna(0.0)
    r12 = px / px.shift(252) - 1
    tb12 = np.exp(np.log1p(rfd).rolling(252).sum()) - 1
    md = month_day(idx)
    hold, nxt, out = None, None, []
    for t in range(len(idx)):
        day = 0.0 if hold is None else float(np.mean([r[a].iloc[t] if on else rfd.iloc[t] for a, on in zip(SLEEVE, hold)]))
        if nxt is not None:
            changed = len(SLEEVE) if hold is None else sum(a != b for a, b in zip(hold, nxt))
            day -= (COST if hold is None else 2 * COST) * changed / len(SLEEVE)
            hold, nxt = nxt, None
        out.append(day if hold is not None or nxt is not None else np.nan)
        if md[t] == k and r12.iloc[t].notna().all() and np.isfinite(tb12.iloc[t]):
            nxt = [bool(r12[a].iloc[t] > tb12.iloc[t]) for a in SLEEVE]
    return pd.Series(out, index=idx).dropna()


def mix(core, other, k, w=W):
    """Equity of w in `core` + (1-w) in `other` (daily return series), rebalanced on trading day k, 0.15% per side."""
    idx = core.index.intersection(other.index)
    a, b = core.reindex(idx).to_numpy(), other.reindex(idx).to_numpy()
    md = month_day(idx)
    va, vb, out = w, 1 - w, []
    for t in range(len(idx)):
        va, vb = va * (1 + a[t]), vb * (1 + b[t])
        if md[t] == k:
            tot = va + vb
            tot -= 2 * COST * abs(va - w * tot)
            va, vb = w * tot, (1 - w) * tot
        out.append(va + vb)
    return pd.Series(out, index=idx) * 100_000


def grow(r):
    return (1 + r).cumprod() * 100_000


def test(core_r, E, rf, window):
    a, z = window
    rows = []
    ief = E["IEF"].pct_change()
    for k in DAYS:
        sl = sleeve_returns(E, rf, k).loc[a:z]
        c = core_r.loc[a:z]
        port = mix(c, sl, k)
        static = mix(c, ief.reindex(c.index).fillna(0.0), k)
        core = grow(c.reindex(port.index).fillna(0.0))
        rows.append({"k": k, "portfolio": R5.stats(port, rf), "core": R5.stats(core, rf), "static": R5.stats(static, rf),
                     "sleeve": R5.stats(grow(sl), rf), "corr_sleeve_core": float(sl.corr(c.reindex(sl.index))),
                     "dd_2008": float((port.loc["2008"] / port.loc[:"2008"].cummax().loc["2008"] - 1).min()) if "2008" in port.index.year.astype(str) else None,
                     "year_2022": {n: float(x.loc["2022"].iloc[-1] / x.loc[:"2021"].iloc[-1] - 1) for n, x in (("portfolio", port), ("core", core), ("static", static))}
                     if (port.index.year == 2022).any() and (port.index.year == 2021).any() else None})
    med = lambda who, key: float(np.median([r[who][key] for r in rows]))  # noqa: E731
    return rows, {who: {key: med(who, key) for key in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for who in ("portfolio", "core", "static", "sleeve")}


def cmd_run():
    OUT.mkdir(parents=True, exist_ok=True)
    E = pd.read_pickle(D / "round8_etfs.pkl")["etfs"]
    F = pd.read_pickle(R5.FUNDS)["funds"]
    G = pd.read_pickle(D / "french" / "gate_inputs.pkl")
    rf_win = risk_free_daily(F, F.index)
    rf_gate = G["rf"]
    mom = G["mom_hi"]
    mom = mom / 100 if mom.abs().max() > 1 else mom          # French files are in percent
    rf_g = rf_gate / 100 if rf_gate.abs().max() > 0.05 else rf_gate
    gate_rows, gate = test(mom, E, rf_g, GATE)
    spmo_r = F["SPMO"].dropna().pct_change().dropna()
    win_rows, win = test(spmo_r, E, rf_win, WINDOW)
    g_ok = {"sharpe_vs_core": gate["portfolio"]["Sharpe"] >= gate["core"]["Sharpe"] + 0.05,
            "sharpe_vs_static": gate["portfolio"]["Sharpe"] > gate["static"]["Sharpe"],
            "dd_vs_core": gate["portfolio"]["Max drawdown"] >= gate["core"]["Max drawdown"] + 0.05,
            "dd_vs_static": gate["portfolio"]["Max drawdown"] >= gate["static"]["Max drawdown"]}
    w_ok = {"sharpe_vs_spmo": win["portfolio"]["Sharpe"] >= win["core"]["Sharpe"],
            "dd_vs_spmo": win["portfolio"]["Max drawdown"] >= win["core"]["Max drawdown"] + 0.03,
            "sharpe_vs_static": win["portfolio"]["Sharpe"] > win["static"]["Sharpe"]}
    out = {"round": 8, "gate": {"window": GATE, "median": gate, "runs": gate_rows, "checks": g_ok, "passes": all(g_ok.values())},
           "window": {"window": WINDOW, "median": win, "runs": win_rows, "checks": w_ok, "passes": all(w_ok.values())}}
    out["passes"] = out["gate"]["passes"] and out["window"]["passes"]
    (RESULTS / "round8.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round8.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    lines = ["# Round 8: a trend-following sleeve next to the momentum core", ""]
    for part, title, core in (("gate", "Gate, 2007-03 to 2015-09 (core = Ken French top momentum decile)", "Momentum decile"),
                              ("window", "In the window, 2015-10 to 2026-09 (core = SPMO)", "SPMO")):
        x = o[part]
        m = x["median"]
        lines += [f"## {title}: {'PASSES' if x['passes'] else 'fails'}", "",
                  "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for who, lab in (("core", f"{core} alone"), ("portfolio", f"75% {core} + 25% trend sleeve"),
                         ("static", f"75% {core} + 25% Treasuries (IEF)"), ("sleeve", "Trend sleeve alone")):
            lines.append(f"| {lab} | {pct(m[who]['CAGR'])} | {m[who]['Sharpe']:.2f} | {pct(m[who]['Volatility'])} | {pct(m[who]['Max drawdown'])} |")
        lines += ["", "Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in x["checks"].items()),
                  f"Correlation of the sleeve with the core (median): {np.median([r['corr_sleeve_core'] for r in x['runs']]):.2f}."]
        y22 = [r["year_2022"] for r in x["runs"] if r.get("year_2022")]
        if y22:
            lines.append("2022 (median): " + ", ".join(f"{n} {np.median([y[n] for y in y22]):+.1%}" for n in ("core", "portfolio", "static")) + ".")
        lines.append("")
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
