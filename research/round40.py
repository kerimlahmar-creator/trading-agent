"""Round 40 (2026-10-07, nightly lab): absolute momentum stock by stock, exposure set by breadth
(journey/journey.yaml, "Round 40 pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history, a 12-1
return and a volatility). A member qualifies when its 12-1 return beats T-bills compounded over the same days. Each
qualifier gets 1 / (eligible members); the rest sits in T-bills, so the invested share = breadth. Round 12's harness
(next-close fills, drifting weights, 0.15% per side on stock trades) with a T-bill leg that trades free.
Comparison: top 100 by risk-adjusted 12-1, fully invested. Info: the qualifiers fully invested at equal weight; all
eligible members at equal weight.
  Gate 2006-01-01..2015-09-30 (round 11 closes to 2013-06-28, round 1 inputs after, as in round 31): median Sharpe >=
  plain + 0.05, median worst drawdown no deeper, median gain > 0 in 2006-2010 and 2011-2015-09.
  Window 2015-10-13..2026-09-29 (same joined prices), only if the gate passes: vs SPMO, standard window bar.

  .venv/bin/python research/round40.py run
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
from round31 import close_panel  # noqa: E402
from data import risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
N = 100
GATE = ("2006-01-01", "2015-09-30")
HALVES = [("2006-01-01", "2010-12-31"), ("2011-01-01", "2015-09-30")]
WINDOW = ("2015-10-13", "2026-09-29")
NAMES = {"ts": "Own-uptrend members, 1/N each, rest in T-bills (breadth exposure)",
         "plain": "Top 100 by risk-adjusted 12-1 momentum (comparison)",
         "ts_full": "Own-uptrend members, fully invested (info)",
         "ew": "All eligible members, equal weight (info)"}


def picks(P, members, k, rf12):
    """{rule: {decision date: {ticker: weight}}} plus breadth by decision date."""
    close = P["close"]
    md = month_day(close.index)
    out, breadth = {n: {} for n in NAMES}, {}
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) < 200:
            continue
        n = len(row)
        q = list(row.index[row["mom"] > rf12.iloc[i]])
        breadth[d] = len(q) / n
        out["ts"][d] = {t: 1.0 / n for t in q}
        out["ts_full"][d] = {t: 1.0 / len(q) for t in q} if q else {}
        out["ew"][d] = {t: 1.0 / n for t in row.index}
        top = (row["mom"] / row["sig"]).sort_values(ascending=False).index[:N]
        out["plain"][d] = {t: 1.0 / N for t in top}
    return out, breadth


def simulate(close, chosen, rf):
    """Daily net returns: stock weights set at the close after each decision, drifting, the rest in T-bills."""
    dates, cols = close.index, list(close.columns)
    pos = {t: j for j, t in enumerate(cols)}
    R = close.pct_change(fill_method=None).fillna(0.0).to_numpy()
    rfa = rf.reindex(dates).fillna(0.0).to_numpy()
    w, cash, pending, out, turn = None, 0.0, None, {}, {}
    for i, d in enumerate(dates):
        day = None
        if w is not None:
            day = float(w @ R[i]) + cash * rfa[i]
            w = w * (1 + R[i]) / (1 + day)
            cash = cash * (1 + rfa[i]) / (1 + day)
        if pending is not None:                        # yesterday's decision trades at today's close
            new = np.zeros(len(cols))
            for t, x in pending.items():
                new[pos[t]] = x
            moved = float(np.abs(new - (w if w is not None else 0.0)).sum())
            day = (1 + (day or 0.0)) * (1 - R12.COST * moved) - 1
            turn[d], w, cash, pending = moved, new, 1.0 - float(new.sum()), None
        if day is not None:
            out[d] = day
        if d in chosen:
            pending = chosen[d]
    return pd.Series(out), pd.Series(turn)


def span(r, rf, a, z):
    return R5.stats(R12.grow(r.loc[a:z]), rf)


def cmd_run():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = close_panel(S, G)
    P = R12.panels(close)
    cum = (1 + rf.reindex(close.index).fillna(0.0)).cumprod()
    rf12 = cum.shift(21) / cum.shift(252) - 1             # T-bills over the same days as the 12-1 return
    members = S["by_index"]["sp500"].members_on
    runs, breadth = [], {}
    for k in R5.DAYS:
        ch, br = picks(P, members, k, rf12)
        if k == 1:
            breadth = br
        x = {"k": k}
        for n in NAMES:
            x[n], x["turn_" + n] = simulate(close, ch[n], rf)
        runs.append(x)
    rows = []
    for x in runs:
        row = {"k": x["k"]}
        for n in NAMES:
            row[n] = span(x[n], rf, *GATE)
            row["halves_" + n] = [span(x[n], rf, a, z)["Sharpe"] for a, z in HALVES]
            t = x["turn_" + n].loc[GATE[0]:GATE[1]]
            row["turnover_" + n] = float(t.sum() / 2 / (len(x[n].loc[GATE[0]:GATE[1]]) / 252))
        row["corr"] = float(x["ts"].loc[GATE[0]:GATE[1]].corr(x["plain"].loc[GATE[0]:GATE[1]]))
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in NAMES}
    half_gain = [float(np.median([r["halves_ts"][j] - r["halves_plain"][j] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["ts"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["ts"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    gb = pd.Series(breadth).loc[GATE[0]:GATE[1]]
    gate = {"span": list(GATE), "median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["ts"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover": {n: float(np.median([r["turnover_" + n] for r in rows])) for n in NAMES},
            "halves": {n: [float(np.median([r["halves_" + n][j] for r in rows])) for j in range(2)] for n in NAMES},
            "corr": float(np.median([r["corr"] for r in rows])),
            "breadth": {"median": float(gb.median()), "min": float(gb.min()), "min_date": str(gb.idxmin().date()),
                        "max": float(gb.max()), "by_year": {str(y): float(v) for y, v in gb.groupby(gb.index.year).mean().items()}},
            "runs": [{"k": r["k"], **{n: r[n]["Sharpe"] for n in NAMES}, **{"dd_" + n: r[n]["Max drawdown"] for n in NAMES}} for r in rows]}
    out = {"round": 40, "gate": gate, "window": None}
    if gate["passes"]:
        a, z = WINDOW
        spmo = F["SPMO"].dropna()
        j = R5.judge([R12.grow(x["ts"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])
        gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
        wchecks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
                   (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
        out["window"] = {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": wchecks, "passes": all(wchecks.values()),
                         "plain_median": R5.judge([R12.grow(x["plain"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])["median"],
                         "spmo": R5.stats(spmo.loc[a:z], rf)}
    out["passes"] = gate["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round40.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round40.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    b = g["breadth"]
    lines = ["# Round 40: absolute momentum stock by stock, exposure set by breadth", "",
             f"## Gate, 2006-01 to 2015-09 (daily, PIT S&P 500, 0.15% per side): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown | Turnover/yr | Sharpe 2006-10 | Sharpe 2011-15 |",
             "|---|---|---|---|---|---|---|---|"]
    for n, lab in NAMES.items():
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} | "
                     f"{pct(g['turnover'][n])} | {g['halves'][n][0]:.2f} | {g['halves'][n][1]:.2f} |")
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2006-2010 "
              f"{g['half_gain'][0]:+.2f}, 2011-2015 {g['half_gain'][1]:+.2f}",
              f"- Breadth (share of members in their own uptrend, schedule 1): median {b['median']:.0%}, lowest {b['min']:.0%} "
              f"({b['min_date']}), highest {b['max']:.0%}; yearly means "
              + ", ".join(f"{y} {v:.0%}" for y, v in b["by_year"].items()),
              f"- Daily return correlation with the comparison {g['corr']:.2f}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("Breadth-exposure absolute momentum (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
