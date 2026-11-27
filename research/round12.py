"""Round 12 (2026-10-01, nightly lab): frog-in-the-pan momentum (journey/journey.yaml, "Round 12 pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history), rank by
risk-adjusted 12-1 momentum, keep the top 200, hold the 100 with the lowest information discreteness
ID = sign(12-1 return) x (share of down days - share of up days) over the same 12-1 days. Equal weight, effective at
the next close, weights drift between rebalances, 0.15% per side on every change. Comparison: top 100 by risk-adjusted
12-1 momentum, same construction.
  Gate 2003-01..2013-05 (round 11's gate closes): median Sharpe >= comparison + 0.05, median worst drawdown no deeper,
  median Sharpe gain > 0 in 2003-2007 and 2008-2013-05.
  Window 2015-10-13..2026-09-29 (frozen inputs), only if the gate passes: vs SPMO, median Sharpe >= SPMO + 0.05, higher
  on >= 4 of 5 schedules, median worst drawdown no deeper, all again through 2025.

  .venv/bin/python research/round12.py run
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
from data import pit_eligible, risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
COST, N, POOL = 0.0015, 100, 200
GATE = ("2003-01-01", "2013-05-31")
HALVES = [("2003-01-01", "2007-12-31"), ("2008-01-01", "2013-05-31")]
WINDOW = ("2015-10-13", "2026-09-29")


def panels(close):
    rets = close.pct_change(fill_method=None)
    mom = close.shift(21) / close.shift(252) - 1
    up = (rets > 0).astype(float).where(rets.notna())
    dn = (rets < 0).astype(float).where(rets.notna())
    # the 12-1 return spans the 231 daily returns ending 21 days ago
    up_s = up.rolling(231, min_periods=180).mean().shift(21)
    dn_s = dn.rolling(231, min_periods=180).mean().shift(21)
    return {"close": close, "mom": mom, "sig": rets.rolling(252, min_periods=200).std(),
            "hist": close.notna().cumsum(), "id": np.sign(mom) * (dn_s - up_s)}


def pick_plain(row):
    return list((row["mom"] / row["sig"]).sort_values(ascending=False).index[:N])


def pick_fip(row):
    pool = row.loc[(row["mom"] / row["sig"]).sort_values(ascending=False).index[:POOL]]
    return list(pool["id"].dropna().sort_values().index[:N])


RULES = {"fip": pick_fip, "plain": pick_plain}


def picks(P, members, k, rule):
    """{decision date: tickers} on trading day k of each month."""
    close = P["close"]
    md = month_day(close.index)
    out = {}
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist", "id")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) >= POOL:
            out[d] = rule(row)
    return out


def simulate(close, chosen):
    """Daily net returns of equal-weight holdings set at the close after each decision; weights drift in between."""
    dates, cols = close.index, list(close.columns)
    pos = {t: j for j, t in enumerate(cols)}
    R = close.pct_change(fill_method=None).fillna(0.0).to_numpy()
    w, pending, out, turn = None, None, {}, {}
    for i, d in enumerate(dates):
        day = None
        if w is not None:
            day = float(w @ R[i])
            w = w * (1 + R[i]) / (1 + day)
        if pending is not None:                        # yesterday's decision trades at today's close
            new = np.zeros(len(cols))
            new[[pos[t] for t in pending]] = 1.0 / len(pending)
            moved = float(np.abs(new - (w if w is not None else 0.0)).sum())
            day = (1 + (day or 0.0)) * (1 - COST * moved) - 1
            turn[d], w, pending = moved, new, None
        if day is not None:
            out[d] = day
        if d in chosen:
            pending = chosen[d]
    return pd.Series(out), pd.Series(turn)


def grow(r):
    return (1 + r).cumprod() * 100_000


def run_rules(close, members, rf, span):
    """{rule: [(k, net returns, turnover)]} for k = 1..5 over span."""
    P = panels(close)
    res = {}
    for name, rule in RULES.items():
        res[name] = []
        for k in R5.DAYS:
            r, tr = simulate(close, picks(P, members, k, rule))
            res[name].append((k, r.loc[span[0]:span[1]], tr.loc[span[0]:span[1]]))
    return res


def gate(close, members, rf):
    res = run_rules(close, members, rf, GATE)
    rows = []
    for (k, rf_, tf), (_, rp, tp) in zip(res["fip"], res["plain"]):
        yrs = len(rf_) / 252
        row = {"k": k, "fip": R5.stats(grow(rf_), rf), "plain": R5.stats(grow(rp), rf),
               "turnover_fip": float(tf.sum() / 2 / yrs), "turnover_plain": float(tp.sum() / 2 / yrs),
               "corr": float(rf_.corr(rp))}
        for j, (a, z) in enumerate(HALVES):
            row[f"half{j + 1}"] = {"fip": R5.stats(grow(rf_.loc[a:z]), rf)["Sharpe"], "plain": R5.stats(grow(rp.loc[a:z]), rf)["Sharpe"]}
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in ("fip", "plain")}
    half_gain = [float(np.median([r[f"half{j + 1}"]["fip"] - r[f"half{j + 1}"]["plain"] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["fip"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["fip"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    return {"span": list(GATE), "median": med, "half_gain": half_gain, "runs": rows, "checks": checks,
            "passes": all(checks.values()), "wins": int(sum(r["fip"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover_fip": float(np.median([r["turnover_fip"] for r in rows])),
            "turnover_plain": float(np.median([r["turnover_plain"] for r in rows])),
            "corr": float(np.median([r["corr"] for r in rows]))}


def window(S, F, rf):
    members = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    spmo = F["SPMO"].dropna()
    res = run_rules(S["close"], members, rf, WINDOW)
    fip = [grow(r) for _, r, _ in res["fip"]]
    plain = [grow(r) for _, r, _ in res["plain"]]
    j = R5.judge(fip, spmo, rf, [[k] for k in R5.DAYS])
    jp = R5.judge(plain, spmo, rf, [[k] for k in R5.DAYS])
    gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
    checks = {f"{p}_{c}": ok for p in ("full", "to_2025") for c, ok in
              (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
    return {"median": j["median"], "plain_median": jp["median"], "gap": gap, "tests": j["tests"], "checks": checks,
            "passes": all(checks.values()), "spmo": R5.stats(spmo.loc[WINDOW[0]:WINDOW[1]], rf),
            "spmo_to_2025": R5.stats(spmo.loc[WINDOW[0]:R5.CUT], rf),
            "corr_fip_plain": float(np.median([a.corr(b) for (_, a, _), (_, b, _) in zip(res["fip"], res["plain"])])),
            "fip_runs": [{"k": k, **R5.stats(grow(r), rf)} for k, r, _ in res["fip"]]}


def cmd_run():
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    S = R1.inputs()
    G = pd.read_pickle(D / "round11_gate_prices.pkl")
    g = gate(G["close"], S["by_index"]["sp500"].members_on, rf)
    out = {"round": 12, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window(S, F, rf)
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round12.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round12.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 12: frog-in-the-pan momentum (winners that rose steadily)", "",
             f"## Gate, 2003-01 to 2013-05: {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("fip", "Top 200 by momentum, the 100 steadiest (low ID)"), ("plain", "Top 100 by risk-adjusted momentum")):
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2003-2007 "
              f"{g['half_gain'][0]:+.2f}, 2008-2013 {g['half_gain'][1]:+.2f}",
              f"- One-way turnover a year: {pct(g['turnover_fip'])} vs {pct(g['turnover_plain'])}; daily return correlation {g['corr']:.2f}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("Frog-in-the-pan (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
