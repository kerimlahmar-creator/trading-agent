"""Round 47 (2026-10-10, nightly lab): step aside when momentum is crowded, Lou-Polk comomentum (journey/journey.yaml,
"Round 47 pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history); winners =
top 100 by risk-adjusted 12-1 momentum. Comomentum = average pairwise correlation of the winners' weekly Fama-French
three-factor residuals over the last 52 weeks (Friday closes, each stock regressed on 1, Mkt-RF, SMB, HML, >= 40 weeks).
Crowded = comomentum above the median of all earlier values on the same schedule (>= 12 of them). Crowded: hold every
eligible member at equal weight; else hold the winners. Round 12's harness (equal weight, next-close fills, drifting
weights, 0.15% per side). Comparison: the winners every month. Info: the equal-weight market every month; share crowded;
winners-minus-market by state.
  Gate 2006-01-01..2015-09-30 (round 11 closes to 2013-06-28, round 1 inputs after, as in round 31): median Sharpe >=
  plain + 0.05, median worst drawdown no deeper, median gain > 0 in 2006-2010 and 2011-2015-09.
  Window 2015-10-13..2026-09-29 (same joined prices), only if the gate passes: vs SPMO, standard window bar.

  .venv/bin/python research/round47.py run
  .venv/bin/python research/round47.py report   (re-renders the report from the json)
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

D, FR, RESULTS = HERE / "data", HERE / "data" / "french", R1.RESULTS
N, WEEKS, MIN_WEEKS, MIN_HIST = 100, 52, 40, 12
GATE = ("2006-01-01", "2015-09-30")
HALVES = [("2006-01-01", "2010-12-31"), ("2011-01-01", "2015-09-30")]
WINDOW = ("2015-10-13", "2026-09-29")
NAMES = {"como": "Winners, equal-weight market when comomentum is high",
         "plain": "Top 100 by risk-adjusted 12-1 momentum (comparison)",
         "market": "Equal-weight eligible S&P 500 members (info)"}


def weekly_factors():
    lines = (FR / "F-F_Research_Data_Factors_daily.csv").read_text().splitlines()
    h = next(i for i, l in enumerate(lines) if ",Mkt-RF" in l)
    rows = [l.split(",") for l in lines[h + 1:] if l.strip()[:8].isdigit() and len(l.split(",")[0].strip()) == 8]
    f = pd.DataFrame([[float(x) for x in r[1:]] for r in rows], columns=["Mkt-RF", "SMB", "HML", "RF"],
                     index=pd.to_datetime([r[0].strip() for r in rows], format="%Y%m%d")) / 100
    f["Mkt"] = f["Mkt-RF"] + f["RF"]
    w = (1 + f[["Mkt", "SMB", "HML", "RF"]]).resample("W-FRI").prod() - 1
    w["Mkt-RF"] = w["Mkt"] - w["RF"]
    last = f.index[-1]
    return w.loc[:last - pd.Timedelta(days=last.dayofweek - 4 if last.dayofweek >= 4 else last.dayofweek + 3)]


def comomentum(WR, FW, d, names):
    wk = WR.loc[:d].iloc[-WEEKS:]               # weeks ending on or before the decision close
    wk = wk.loc[wk.index.intersection(FW.index)]
    if len(wk) < MIN_WEEKS:
        return None
    Y = wk[names].sub(FW.loc[wk.index, "RF"], axis=0)
    Y = Y.loc[:, Y.notna().all()]
    if Y.shape[1] < 50:
        return None
    X = np.column_stack([np.ones(len(Y)), FW.loc[Y.index, ["Mkt-RF", "SMB", "HML"]].to_numpy()])
    B = np.linalg.lstsq(X, Y.to_numpy(), rcond=None)[0]
    C = np.corrcoef((Y.to_numpy() - X @ B).T)
    n = C.shape[0]
    return float((C.sum() - n) / (n * (n - 1)))


def picks(P, members, k, WR, FW):
    close = P["close"]
    md = month_day(close.index)
    out, hist, log = {n: {} for n in NAMES}, [], []
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) < 200:
            continue
        win = list((row["mom"] / row["sig"]).sort_values(ascending=False).index[:N])
        c = comomentum(WR, FW, d, win)
        crowded = bool(c is not None and len(hist) >= MIN_HIST and c > np.median(hist))
        if c is not None:
            hist.append(c)
        out["plain"][d], out["market"][d] = win, list(row.index)
        out["como"][d] = list(row.index) if crowded else win
        log.append((d, c, crowded))
    return out, log


def span(r, rf, a, z):
    return R5.stats(R12.grow(r.loc[a:z]), rf)


def cmd_run():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = close_panel(S, G)
    P = R12.panels(close)
    WR = close.resample("W-FRI").last().pct_change(fill_method=None)
    FW = weekly_factors()
    members = S["by_index"]["sp500"].members_on
    runs, log1 = [], []
    for k in R5.DAYS:
        ch, lg = picks(P, members, k, WR, FW)
        if k == 1:
            log1 = lg
        x = {"k": k, "crowded": float(np.mean([c for d, _, c in lg if GATE[0] <= str(d.date()) <= GATE[1]]))}
        for n in NAMES:
            x[n], x["turn_" + n] = R12.simulate(close, ch[n])
        runs.append(x)
        print(f"k={k} done", flush=True)
    rows = []
    for x in runs:
        row = {"k": x["k"], "crowded": x["crowded"]}
        for n in NAMES:
            row[n] = span(x[n], rf, *GATE)
            row["halves_" + n] = [span(x[n], rf, a, z)["Sharpe"] for a, z in HALVES]
            t = x["turn_" + n].loc[GATE[0]:GATE[1]]
            row["turnover_" + n] = float(t.sum() / 2 / (len(x[n].loc[GATE[0]:GATE[1]]) / 252))
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in NAMES}
    half_gain = [float(np.median([r["halves_como"][j] - r["halves_plain"][j] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["como"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["como"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    # info: winners minus market over each holding month (schedule k = 1), by state
    x1 = runs[0]
    dts = [d for d, _, _ in log1]
    state = {d: c for d, _, c in log1}
    spread = []
    for a, z in zip(dts[:-1], dts[1:]):
        if not (GATE[0] <= str(a.date()) <= GATE[1]):
            continue
        pr = float((1 + x1["plain"].loc[a:z].iloc[1:]).prod() - 1)
        mr = float((1 + x1["market"].loc[a:z].iloc[1:]).prod() - 1)
        spread.append((state[a], pr - mr))
    sp = {lab: float(np.mean([s for c, s in spread if c == flag])) if any(c == flag for c, _ in spread) else None
          for lab, flag in (("crowded", True), ("uncrowded", False))}
    cv = [(str(d.date()), c, s) for d, c, s in log1 if c is not None]
    gate = {"span": list(GATE), "median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["como"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover": {n: float(np.median([r["turnover_" + n] for r in rows])) for n in NAMES},
            "halves": {n: [float(np.median([r["halves_" + n][j] for r in rows])) for j in range(2)] for n in NAMES},
            "crowded_share": float(np.median([r["crowded"] for r in rows])), "spread_by_state": sp,
            "n_spread_months": {"crowded": sum(c for c, _ in spread), "uncrowded": sum(not c for c, _ in spread)},
            "comomentum_k1": cv,
            "runs": [{"k": r["k"], **{n: r[n]["Sharpe"] for n in NAMES}, **{"dd_" + n: r[n]["Max drawdown"] for n in NAMES}} for r in rows]}
    out = {"round": 47, "gate": gate, "window": None}
    if gate["passes"]:
        a, z = WINDOW
        spmo = F["SPMO"].dropna()
        j = R5.judge([R12.grow(x["como"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])
        gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
        wchecks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
                   (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
        out["window"] = {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": wchecks, "passes": all(wchecks.values()),
                         "plain_median": R5.judge([R12.grow(x["plain"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])["median"],
                         "spmo": R5.stats(spmo.loc[a:z], rf)}
    out["passes"] = gate["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round47.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round47.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 47: step aside when momentum is crowded (comomentum)", "",
             f"## Gate, 2006-01 to 2015-09 (daily, PIT S&P 500, 0.15% per side): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown | Turnover/yr | Sharpe 2006-10 | Sharpe 2011-15 |",
             "|---|---|---|---|---|---|---|---|"]
    for n, lab in NAMES.items():
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} | "
                     f"{pct(g['turnover'][n])} | {g['halves'][n][0]:.2f} | {g['halves'][n][1]:.2f} |")
    sp = g["spread_by_state"]
    f = lambda v: pct(v) if v is not None else "n/a"  # noqa: E731
    cv = [c for d, c, _ in g["comomentum_k1"] if GATE[0] <= d <= GATE[1]]
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2006-2010 "
              f"{g['half_gain'][0]:+.2f}, 2011-2015 {g['half_gain'][1]:+.2f}",
              f"- Months marked crowded: {pct(g['crowded_share'])} (median of schedules)",
              f"- Winners minus equal-weight market per month (decision day 1): crowded months {f(sp['crowded'])} "
              f"({g['n_spread_months']['crowded']} months), uncrowded {f(sp['uncrowded'])} ({g['n_spread_months']['uncrowded']} months)",
              f"- Comomentum in the gate (decision day 1): min {min(cv):.3f}, median {np.median(cv):.3f}, max {max(cv):.3f}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("Comomentum switch (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


def cmd_report():
    """Re-render the report from round47.json (same-night fix of a report-only crash; no backtest)."""
    o = json.loads((RESULTS / "round47.json").read_text())
    (RESULTS / "round47.md").write_text(report(o))
    print(report(o))


if __name__ == "__main__":
    {"run": cmd_run, "report": cmd_report}[sys.argv[1]]()
