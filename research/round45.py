"""Round 45 (2026-10-08, nightly lab): winners that just raised their dividend (journey/journey.yaml, "Round 45
pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history); keep the top
200 by risk-adjusted 12-1 momentum. Raiser = latest dividend with ex-date in (d-100, d] > 1.01 x latest dividend with
ex-date in (d-465, d-265] (Yahoo split-adjusted dividends). Hold the raisers among the top 200 (best momentum first),
filled to 100 with the highest-momentum non-raisers. Round 12's harness (equal weight, next-close fills, drifting
weights, 0.15% per side). Comparison: top 100 by risk-adjusted 12-1. Info: the other 100 of the top 200; raiser count.
  Dividends: Yahoo, every ticker in the joined price panel (research/data/round45_dividends.pkl).
  Gate 2006-01-01..2015-09-30 (round 11 closes to 2013-06-28, round 1 inputs after, as in round 31): median Sharpe >=
  plain + 0.05, median worst drawdown no deeper, median gain > 0 in 2006-2010 and 2011-2015-09.
  Window 2015-10-13..2026-09-29 (same joined prices), only if the gate passes: vs SPMO, standard window bar.

  .venv/bin/python research/round45.py fetch
  .venv/bin/python research/round45.py run
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import round1 as R1  # noqa: E402
import round5 as R5  # noqa: E402
import round12 as R12  # noqa: E402
from round31 import close_panel  # noqa: E402
from data import risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
DIV = D / "round45_dividends.pkl"
N, POOL = 100, 200
GATE = ("2006-01-01", "2015-09-30")
HALVES = [("2006-01-01", "2010-12-31"), ("2011-01-01", "2015-09-30")]
WINDOW = ("2015-10-13", "2026-09-29")
NAMES = {"raise": "Top-200 winners that raised their dividend, filled by momentum (100)",
         "plain": "Top 100 by risk-adjusted 12-1 momentum (comparison)",
         "rest": "Other 100 of the top 200 (info)"}


def cmd_fetch():
    import time
    import yfinance as yf
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    close = close_panel(S, G)
    tick = [t for t in close.columns if close[t].notna().any()]

    def one(t):
        for attempt in range(3):
            try:
                s = yf.Ticker(t).dividends
                s.index = pd.DatetimeIndex(s.index).tz_localize(None).normalize()
                return t, s.astype(float), None
            except Exception as e:  # noqa: BLE001
                err = repr(e)
                time.sleep(3 * (attempt + 1))
        return t, None, err

    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(one, tick))
    divs = {t: s for t, s, _ in res if s is not None}
    fail = {t: e for t, s, e in res if s is None}
    pd.to_pickle({"dividends": divs, "failed": fail, "fetched": pd.Timestamp.now(),
                  "note": "Yahoo split-adjusted dividends by ex-date for every ticker in the joined price panel"}, DIV)
    print(f"{len(tick)} tickers, {len(divs)} fetched ({sum(len(s) > 0 for s in divs.values())} with dividends), {len(fail)} failed")


def raiser(s, d):
    if s is None or s.empty:
        return False
    cur = s.loc[d - pd.Timedelta(days=99):d]
    prev = s.loc[d - pd.Timedelta(days=464):d - pd.Timedelta(days=265)]
    return bool(len(cur) and len(prev) and cur.iloc[-1] > 1.01 * prev.iloc[-1])


def picks(P, members, k, divs):
    close = P["close"]
    md = month_day(close.index)
    out, cnt = {n: {} for n in NAMES}, []
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) < POOL:
            continue
        score = (row["mom"] / row["sig"]).sort_values(ascending=False)
        pool = pd.DataFrame({"score": score.iloc[:POOL]})
        pool["raised"] = [raiser(divs.get(t), d) for t in pool.index]
        order = list(pool.sort_values(["raised", "score"], ascending=[False, False]).index)
        out["plain"][d] = list(score.index[:N])
        out["raise"][d], out["rest"][d] = order[:N], order[N:]
        cnt.append((d, int(pool["raised"].sum()), int(sum(t in divs for t in pool.index))))
    return out, cnt


def span(r, rf, a, z):
    return R5.stats(R12.grow(r.loc[a:z]), rf)


def cmd_run():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = close_panel(S, G)
    P = R12.panels(close)
    V = pd.read_pickle(DIV)
    divs = V["dividends"]
    members = S["by_index"]["sp500"].members_on
    runs, cnt = [], []
    for k in R5.DAYS:
        ch, c = picks(P, members, k, divs)
        if k == 1:
            cnt = c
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
        row["corr"] = float(x["raise"].loc[GATE[0]:GATE[1]].corr(x["plain"].loc[GATE[0]:GATE[1]]))
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in NAMES}
    half_gain = [float(np.median([r["halves_raise"][j] - r["halves_plain"][j] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["raise"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["raise"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    cg = [c for c in cnt if GATE[0] <= str(c[0].date()) <= GATE[1]]
    gate = {"span": list(GATE), "median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["raise"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover": {n: float(np.median([r["turnover_" + n] for r in rows])) for n in NAMES},
            "halves": {n: [float(np.median([r["halves_" + n][j] for r in rows])) for j in range(2)] for n in NAMES},
            "corr": float(np.median([r["corr"] for r in rows])),
            "raisers_in_top200": {"median": float(np.median([c[1] for c in cg])), "min": int(min(c[1] for c in cg)),
                                  "max": int(max(c[1] for c in cg))},
            "pool_fetched": float(np.median([c[2] for c in cg])), "fetch_failed": len(V["failed"]),
            "runs": [{"k": r["k"], **{n: r[n]["Sharpe"] for n in NAMES}, **{"dd_" + n: r[n]["Max drawdown"] for n in NAMES}} for r in rows]}
    out = {"round": 45, "gate": gate, "window": None}
    if gate["passes"]:
        a, z = WINDOW
        spmo = F["SPMO"].dropna()
        j = R5.judge([R12.grow(x["raise"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])
        gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
        wchecks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
                   (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
        out["window"] = {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": wchecks, "passes": all(wchecks.values()),
                         "plain_median": R5.judge([R12.grow(x["plain"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])["median"],
                         "spmo": R5.stats(spmo.loc[a:z], rf)}
    out["passes"] = gate["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round45.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round45.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 45: winners that just raised their dividend", "",
             f"## Gate, 2006-01 to 2015-09 (daily, PIT S&P 500, 0.15% per side): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown | Turnover/yr | Sharpe 2006-10 | Sharpe 2011-15 |",
             "|---|---|---|---|---|---|---|---|"]
    for n, lab in NAMES.items():
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} | "
                     f"{pct(g['turnover'][n])} | {g['halves'][n][0]:.2f} | {g['halves'][n][1]:.2f} |")
    rz = g["raisers_in_top200"]
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2006-2010 "
              f"{g['half_gain'][0]:+.2f}, 2011-2015 {g['half_gain'][1]:+.2f}",
              f"- Daily return correlation with the comparison {g['corr']:.2f}",
              f"- Raisers in the top 200 (decision day 1): median {rz['median']:.0f} (min {rz['min']}, max {rz['max']}); median "
              f"{g['pool_fetched']:.0f} of the top 200 had a dividend record fetched; {g['fetch_failed']} tickers failed to fetch",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("Dividend-raising winners (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"fetch": cmd_fetch, "run": cmd_run}[sys.argv[1]]()
