"""Round 44 (2026-10-08, nightly lab): winners in the spotlight (journey/journey.yaml, "Round 44 pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history); keep the top
200 by risk-adjusted 12-1 momentum. Abnormal volume = mean share volume over the last 21 trading days / mean over days
22-252 back. Hold the 100 with the highest abnormal volume (no volume: last, by momentum). Round 12's harness (equal
weight, next-close fills, drifting weights, 0.15% per side). Comparison: top 100 by risk-adjusted 12-1. Info: the other
100 of the top 200 (quietest winners).
  Volume: Yahoo for the round 11 gate tickers to 2013-06-28 (research/data/round44_volume.pkl, kept where the fetched
  closes match the frozen gate closes within a 1% median gap), round 1's frozen volume after.
  Gate 2006-01-01..2015-09-30 (round 11 closes to 2013-06-28, round 1 inputs after, as in round 31): median Sharpe >=
  plain + 0.05, median worst drawdown no deeper, median gain > 0 in 2006-2010 and 2011-2015-09.
  Window 2015-10-13..2026-09-29 (same joined prices), only if the gate passes: vs SPMO, standard window bar.

  .venv/bin/python research/round44.py fetch
  .venv/bin/python research/round44.py run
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
import round12 as R12  # noqa: E402
from round31 import CUT, close_panel  # noqa: E402
from data import risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
VOL = D / "round44_volume.pkl"
N, POOL = 100, 200
GATE = ("2006-01-01", "2015-09-30")
HALVES = [("2006-01-01", "2010-12-31"), ("2011-01-01", "2015-09-30")]
WINDOW = ("2015-10-13", "2026-09-29")
NAMES = {"loud": "Top-200 winners with the highest abnormal volume (100)",
         "plain": "Top 100 by risk-adjusted 12-1 momentum (comparison)",
         "quiet": "Other 100 of the top 200, quietest (info)"}


def cmd_fetch():
    import yfinance as yf
    G = pd.read_pickle(D / "round11_gate_prices.pkl")
    tick = list(G["close"].columns)
    import time
    close, vol = pd.DataFrame(), pd.DataFrame()
    todo = tick
    for attempt in range(4):                        # Yahoo drops random tickers under load; retry the missing ones in batches
        for b in range(0, len(todo), 60):
            raw = yf.download(todo[b:b + 60], start="2004-12-01", end="2013-07-01", auto_adjust=True, progress=False, threads=False)
            c, v = raw["Close"].dropna(axis=1, how="all"), raw["Volume"]
            close, vol = pd.concat([close, c], axis=1), pd.concat([vol, v[c.columns]], axis=1)
            time.sleep(2)
        todo = [t for t in tick if t not in close.columns]
        print(f"attempt {attempt + 1}: {len(todo)} missing")
        if not todo:
            break
        time.sleep(20)
    close, vol = close.reindex(columns=tick), vol.reindex(columns=tick)
    g = G["close"].loc["2004-12-01":"2013-06-28"]
    gap = {}
    for t in tick:
        a, b = close[t].reindex(g.index), g[t]
        ok = a.notna() & b.notna() & (b > 0)
        gap[t] = float((a[ok] / b[ok] - 1).abs().median()) if ok.sum() >= 250 else np.nan
    gap = pd.Series(gap)
    keep = gap[gap < 0.01].index
    out = {"volume": vol[keep].loc[:"2013-06-28"], "gap": gap, "fetched": pd.Timestamp.now(),
           "note": "Yahoo share volume (auto_adjust) for round 11 gate tickers, kept where closes match the frozen gate closes "
                   "within a 1% median gap"}
    pd.to_pickle(out, VOL)
    print(f"{len(tick)} tickers, {int(close.notna().any().sum())} fetched, {len(keep)} kept (close gap < 1%)")


def volume_panel(S, close):
    v0 = pd.read_pickle(VOL)["volume"].loc[:CUT]
    v1 = S["volume"].loc[S["volume"].index > CUT]
    v = pd.concat([v0.reindex(columns=close.columns), v1.reindex(columns=close.columns)]).reindex(close.index)
    return v.where(v > 0)


def picks(P, members, k):
    close = P["close"]
    md = month_day(close.index)
    out, cov = {n: {} for n in NAMES}, []
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist", "abv")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) < POOL:
            continue
        score = (row["mom"] / row["sig"]).sort_values(ascending=False)
        pool = pd.DataFrame({"score": score.iloc[:POOL], "abv": row["abv"].reindex(score.index[:POOL])})
        pool["key"] = pool["abv"].fillna(-np.inf)
        order = list(pool.sort_values(["key", "score"], ascending=[False, False]).index)
        out["plain"][d] = list(score.index[:N])
        out["loud"][d], out["quiet"][d] = order[:N], order[N:]
        cov.append((d, int(pool["abv"].notna().sum()), float(pool["abv"].median())))
    return out, cov


def span(r, rf, a, z):
    return R5.stats(R12.grow(r.loc[a:z]), rf)


def cmd_run():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = close_panel(S, G)
    P = R12.panels(close)
    v = volume_panel(S, close)
    recent = v.rolling(21, min_periods=15).mean()
    prior = v.shift(21).rolling(231, min_periods=150).mean()
    P["abv"] = recent / prior
    members = S["by_index"]["sp500"].members_on
    runs, cov = [], []
    for k in R5.DAYS:
        ch, c = picks(P, members, k)
        if k == 1:
            cov = c
        x = {"k": k}
        for n in NAMES:
            x[n], x["turn_" + n] = R12.simulate(close, ch[n])
        runs.append(x)
    rows = []
    for x in runs:
        row = {"k": x["k"]}
        for n in NAMES:
            row[n] = span(x[n], rf, *GATE)
            row["halves_" + n] = [span(x[n], rf, a, z)["Sharpe"] for a, z in HALVES]
            t = x["turn_" + n].loc[GATE[0]:GATE[1]]
            row["turnover_" + n] = float(t.sum() / 2 / (len(x[n].loc[GATE[0]:GATE[1]]) / 252))
        row["corr"] = float(x["loud"].loc[GATE[0]:GATE[1]].corr(x["plain"].loc[GATE[0]:GATE[1]]))
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in NAMES}
    half_gain = [float(np.median([r["halves_loud"][j] - r["halves_plain"][j] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["loud"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["loud"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    cg = [c for c in cov if GATE[0] <= str(c[0].date()) <= GATE[1]]
    gate = {"span": list(GATE), "median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["loud"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover": {n: float(np.median([r["turnover_" + n] for r in rows])) for n in NAMES},
            "halves": {n: [float(np.median([r["halves_" + n][j] for r in rows])) for j in range(2)] for n in NAMES},
            "corr": float(np.median([r["corr"] for r in rows])),
            "pool_with_volume": {"median": float(np.median([c[1] for c in cg])), "min": int(min(c[1] for c in cg))},
            "abv_median": float(np.median([c[2] for c in cg])),
            "runs": [{"k": r["k"], **{n: r[n]["Sharpe"] for n in NAMES}, **{"dd_" + n: r[n]["Max drawdown"] for n in NAMES}} for r in rows]}
    out = {"round": 44, "gate": gate, "window": None}
    if gate["passes"]:
        a, z = WINDOW
        spmo = F["SPMO"].dropna()
        j = R5.judge([R12.grow(x["loud"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])
        gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
        wchecks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
                   (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
        out["window"] = {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": wchecks, "passes": all(wchecks.values()),
                         "plain_median": R5.judge([R12.grow(x["plain"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])["median"],
                         "spmo": R5.stats(spmo.loc[a:z], rf)}
    out["passes"] = gate["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round44.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round44.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 44: winners in the spotlight (abnormal volume)", "",
             f"## Gate, 2006-01 to 2015-09 (daily, PIT S&P 500, 0.15% per side): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown | Turnover/yr | Sharpe 2006-10 | Sharpe 2011-15 |",
             "|---|---|---|---|---|---|---|---|"]
    for n, lab in NAMES.items():
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} | "
                     f"{pct(g['turnover'][n])} | {g['halves'][n][0]:.2f} | {g['halves'][n][1]:.2f} |")
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2006-2010 "
              f"{g['half_gain'][0]:+.2f}, 2011-2015 {g['half_gain'][1]:+.2f}",
              f"- Daily return correlation with the comparison {g['corr']:.2f}",
              f"- Volume coverage (decision day 1): median {g['pool_with_volume']['median']:.0f} of the top 200 had abnormal volume "
              f"(min {g['pool_with_volume']['min']}); median abnormal volume {g['abv_median']:.2f}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("Loudest winners (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"fetch": cmd_fetch, "run": cmd_run}[sys.argv[1]]()
