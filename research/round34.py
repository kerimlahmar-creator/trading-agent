"""Round 34 (2026-10-02, nightly lab): momentum measured on overnight returns only (journey/journey.yaml,
"Round 34 pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history), rank by
the 12-1 overnight return (compounded close-to-next-open returns over the 231 days ending 21 days ago) divided by the
standard deviation of those nightly returns (>= 180 valid nights); opens outside 0.5x-2x the same day's close are
blanked first (round11.clean_opens). Hold the top 100, equal weight, close to close, round 12's harness (next-close
fills, drifting weights, 0.15% per side). Comparison: top 100 by risk-adjusted 12-1 momentum, same harness.
Info: the same with intraday (open-to-close) returns.
  Gate 2003-01..2013-05 (round 11's gate closes and opens): median Sharpe >= comparison + 0.05, median worst drawdown
  no deeper, median Sharpe gain > 0 in 2003-2007 and 2008-2013-05.
  Window 2015-10-13..2026-09-29 (frozen inputs), only if the gate passes: vs SPMO, median Sharpe >= SPMO + 0.05, higher
  on >= 4 of 5 schedules, median worst drawdown no deeper, all again through 2025.

  .venv/bin/python research/round34.py run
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
from round11 import clean_opens  # noqa: E402
from round12 import simulate, grow, GATE, HALVES, WINDOW, N, POOL  # noqa: E402
from data import pit_eligible, risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
NAMES = {"overnight": "Top 100 by risk-adjusted 12-1 overnight return",
         "plain": "Top 100 by risk-adjusted 12-1 momentum (comparison)",
         "intraday": "Top 100 by risk-adjusted 12-1 intraday return (info)"}


def leg(r):
    """Risk-adjusted 12-1 compounded return of a daily return panel (231 days ending 21 days ago, >= 180 valid)."""
    lr = np.log1p(r)
    cum = np.expm1(lr.rolling(231, min_periods=180).sum().shift(21))
    sd = r.rolling(231, min_periods=180).std().shift(21)
    return cum / sd.where(sd > 0)


def panels(close, opens):
    opens, bad = clean_opens(close, opens)
    on = opens / close.shift(1) - 1
    intra = close / opens - 1
    mom = close.shift(21) / close.shift(252) - 1
    sig = close.pct_change(fill_method=None).rolling(252, min_periods=200).std()
    return {"close": close, "hist": close.notna().cumsum(), "plain": mom / sig.where(sig > 0),
            "overnight": leg(on), "intraday": leg(intra)}, bad


def picks(P, members, k, rule):
    close = P["close"]
    md = month_day(close.index)
    out = {}
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "hist", "plain", rule)})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["plain"].notna()]
        if len(row) >= POOL:
            out[d] = list(row[rule].dropna().sort_values(ascending=False).index[:N])
    return out


def run_rules(close, opens, members, span):
    P, bad = panels(close, opens)
    res, overlap = {}, []
    for name in NAMES:
        res[name] = []
        for k in R5.DAYS:
            ch = picks(P, members, k, name)
            if name == "overnight":
                pl = picks(P, members, k, "plain")
                overlap += [len(set(ch[d]) & set(pl[d])) / N for d in ch if d in pl and span[0] <= str(d.date()) <= span[1]]
            r, tr = simulate(close, ch)
            res[name].append((k, r.loc[span[0]:span[1]], tr.loc[span[0]:span[1]]))
    return res, float(np.median(overlap)), bad


def gate(close, opens, members, rf):
    res, overlap, bad = run_rules(close, opens, members, GATE)
    rows = []
    for i, k in enumerate(R5.DAYS):
        row = {"k": k}
        for n in NAMES:
            r, tr = res[n][i][1], res[n][i][2]
            row[n] = R5.stats(grow(r), rf)
            row["turnover_" + n] = float(tr.sum() / 2 / (len(r) / 252))
            row["halves_" + n] = [R5.stats(grow(r.loc[a:z]), rf)["Sharpe"] for a, z in HALVES]
        row["corr"] = float(res["overnight"][i][1].corr(res["plain"][i][1]))
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in NAMES}
    half_gain = [float(np.median([r["halves_overnight"][j] - r["halves_plain"][j] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["overnight"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["overnight"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    return {"span": list(GATE), "median": med, "half_gain": half_gain, "runs": rows, "checks": checks,
            "passes": all(checks.values()), "wins": int(sum(r["overnight"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover": {n: float(np.median([r["turnover_" + n] for r in rows])) for n in NAMES},
            "corr": float(np.median([r["corr"] for r in rows])), "overlap": overlap,
            "blanked_opens": int(sum(bad.values()))}


def window(S, F, rf):
    members = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    spmo = F["SPMO"].dropna()
    res, overlap, bad = run_rules(S["close"], S["opens"], members, WINDOW)
    cand = [grow(r) for _, r, _ in res["overnight"]]
    plain = [grow(r) for _, r, _ in res["plain"]]
    j = R5.judge(cand, spmo, rf, [[k] for k in R5.DAYS])
    jp = R5.judge(plain, spmo, rf, [[k] for k in R5.DAYS])
    gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
    checks = {f"{p}_{c}": ok for p in ("full", "to_2025") for c, ok in
              (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
    return {"median": j["median"], "plain_median": jp["median"], "gap": gap, "tests": j["tests"], "checks": checks,
            "passes": all(checks.values()), "spmo": R5.stats(spmo.loc[WINDOW[0]:WINDOW[1]], rf), "overlap": overlap,
            "runs": [{"k": k, **R5.stats(grow(r), rf)} for k, r, _ in res["overnight"]]}


def cmd_run():
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    S = R1.inputs()
    G = pd.read_pickle(D / "round11_gate_prices.pkl")
    g = gate(G["close"], G["open"], S["by_index"]["sp500"].members_on, rf)
    out = {"round": 34, "gate": g, "window": None}
    if g["passes"]:
        out["window"] = window(S, F, rf)
    out["passes"] = g["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round34.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round34.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 34: momentum measured on overnight returns only", "",
             f"## Gate, 2003-01 to 2013-05: {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown | Turnover/yr |",
             "|---|---|---|---|---|---|"]
    for n, lab in NAMES.items():
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} | {pct(g['turnover'][n])} |")
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2003-2007 "
              f"{g['half_gain'][0]:+.2f}, 2008-2013 {g['half_gain'][1]:+.2f}",
              f"- Daily return correlation with the comparison {g['corr']:.2f}; median share of picks in common {g['overlap']:.0%}",
              f"- Bad opens blanked (round 11 rule): {g['blanked_opens']}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("Overnight momentum (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
