"""Round 48 (2026-10-10, nightly lab): winners in winning industries (journey/journey.yaml, "Round 48 pre-registered").

Industry = Ken French's 12 industries from each company's SIC code (SEC submissions file; CIKs from round 6's map).
On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history). Industry
momentum = equal-weighted mean 12-month return of the industry's eligible members (>= 5 of them); keep the top 4 of 12.
Hold the top 100 by risk-adjusted 12-1 momentum among stocks in those industries, filled to 100 with the best others.
Round 12's harness (equal weight, next-close fills, drifting weights, 0.15% per side). Comparison: top 100 by
risk-adjusted 12-1. Info: top 100 outside the top-4 industries; overlap of the plain top 100 with them; SIC coverage.
  Gate 2006-01-01..2015-09-30 (round 11 closes to 2013-06-28, round 1 inputs after, as in round 31): median Sharpe >=
  plain + 0.05, median worst drawdown no deeper, median gain > 0 in 2006-2010 and 2011-2015-09.
  Window 2015-10-13..2026-09-29 (same joined prices), only if the gate passes: vs SPMO, standard window bar.

  .venv/bin/python research/round48.py fetch
  .venv/bin/python research/round48.py run
"""
import json
import sys
import time
import urllib.error
import urllib.request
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
SIC = D / "round48_sic.pkl"
UA = "MomentumAgentResearch/1.0 personal research script"
N, TOP_IND, MIN_MEMBERS = 100, 4, 5
GATE = ("2006-01-01", "2015-09-30")
HALVES = [("2006-01-01", "2010-12-31"), ("2011-01-01", "2015-09-30")]
WINDOW = ("2015-10-13", "2026-09-29")
NAMES = {"ind": "Top 100 winners within the top-4 industries",
         "plain": "Top 100 by risk-adjusted 12-1 momentum (comparison)",
         "outside": "Top 100 winners outside the top-4 industries (info)"}
# Ken French's 12-industry SIC ranges (Siccodes12); anything else is Other
FF12 = {"NoDur": [(100, 999), (2000, 2399), (2700, 2749), (2770, 2799), (3100, 3199), (3940, 3989)],
        "Durbl": [(2500, 2519), (2590, 2599), (3630, 3659), (3710, 3711), (3714, 3714), (3716, 3716), (3750, 3751),
                  (3792, 3792), (3900, 3939), (3990, 3999)],
        "Manuf": [(2520, 2589), (2600, 2699), (2750, 2769), (3000, 3099), (3200, 3569), (3580, 3629), (3700, 3709),
                  (3712, 3713), (3715, 3715), (3717, 3749), (3752, 3791), (3793, 3799), (3830, 3839), (3860, 3899)],
        "Enrgy": [(1200, 1399), (2900, 2999)],
        "Chems": [(2800, 2829), (2840, 2899)],
        "BusEq": [(3570, 3579), (3660, 3692), (3694, 3699), (3810, 3829), (7370, 7379)],
        "Telcm": [(4800, 4899)],
        "Utils": [(4900, 4949)],
        "Shops": [(5000, 5999), (7200, 7299), (7600, 7699)],
        "Hlth": [(2830, 2839), (3693, 3693), (3840, 3859), (8000, 8099)],
        "Money": [(6000, 6999)]}


def ff12(sic):
    for name, ranges in FF12.items():
        if any(a <= sic <= b for a, b in ranges):
            return name
    return "Other"


def cmd_fetch():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    close = close_panel(S, G)
    cikmap = pd.read_pickle(D / "round6_cik.pkl")
    tick = [t for t in close.columns if close[t].notna().any() and t in cikmap]
    ciks = sorted({c for t in tick for c in cikmap[t]})
    sic, fail = {}, {}
    for c in ciks:
        url = f"https://data.sec.gov/submissions/CIK{c:010d}.json"
        for attempt in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                    js = json.load(r)
                s = str(js.get("sic") or "").strip()
                sic[c] = {"sic": int(s) if s.isdigit() else None, "desc": js.get("sicDescription"), "name": js.get("name")}
                break
            except Exception as e:  # noqa: BLE001
                fail[c] = repr(e)
                time.sleep(2 * (attempt + 1))
        else:
            continue
        fail.pop(c, None)
        time.sleep(0.15)
    by_ticker = {}
    for t in tick:
        codes = [sic[c]["sic"] for c in sorted(cikmap[t]) if c in sic and sic[c]["sic"]]
        if codes:
            by_ticker[t] = {"sic": codes[0], "ff12": ff12(codes[0])}
    pd.to_pickle({"by_ticker": by_ticker, "by_cik": sic, "failed": fail, "fetched": pd.Timestamp.now(),
                  "note": "SEC submissions SIC codes (current), mapped to Ken French's 12 industries"}, SIC)
    print(f"{len(tick)} mapped tickers, {len(ciks)} CIKs, {len(sic)} fetched, {len(fail)} failed, {len(by_ticker)} tickers with an industry")


def picks(P, members, k, ind):
    close = P["close"]
    md = month_day(close.index)
    r12 = close / close.shift(252) - 1
    out, log = {n: {} for n in NAMES}, []
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252:
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) < 200:
            continue
        row["ind"] = [ind.get(t) for t in row.index]
        row["r12"] = r12.iloc[i][row.index]
        g = row.dropna(subset=["ind", "r12"]).groupby("ind")["r12"].agg(["mean", "size"])
        g = g[g["size"] >= MIN_MEMBERS].sort_values("mean", ascending=False)
        top = set(g.index[:TOP_IND])
        score = (row["mom"] / row["sig"]).sort_values(ascending=False)
        inside = [t for t in score.index if row.at[t, "ind"] in top]
        outside = [t for t in score.index if row.at[t, "ind"] not in top]
        plain = list(score.index[:N])
        out["plain"][d] = plain
        out["ind"][d] = inside[:N] + outside[:max(0, N - len(inside))]
        out["outside"][d] = outside[:N]
        log.append((d, sorted(top), sum(t in set(inside) for t in plain), len(inside), float(row["ind"].notna().mean())))
    return out, log


def span(r, rf, a, z):
    return R5.stats(R12.grow(r.loc[a:z]), rf)


def cmd_run():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = close_panel(S, G)
    P = R12.panels(close)
    V = pd.read_pickle(SIC)
    ind = {t: v["ff12"] for t, v in V["by_ticker"].items()}
    members = S["by_index"]["sp500"].members_on
    runs, log1 = [], []
    for k in R5.DAYS:
        ch, lg = picks(P, members, k, ind)
        if k == 1:
            log1 = lg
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
        row["corr"] = float(x["ind"].loc[GATE[0]:GATE[1]].corr(x["plain"].loc[GATE[0]:GATE[1]]))
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in NAMES}
    half_gain = [float(np.median([r["halves_ind"][j] - r["halves_plain"][j] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["ind"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["ind"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    lg = [x for x in log1 if GATE[0] <= str(x[0].date()) <= GATE[1]]
    tops = pd.Series([i for x in lg for i in x[1]]).value_counts()
    gate = {"span": list(GATE), "median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["ind"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover": {n: float(np.median([r["turnover_" + n] for r in rows])) for n in NAMES},
            "halves": {n: [float(np.median([r["halves_" + n][j] for r in rows])) for j in range(2)] for n in NAMES},
            "corr": float(np.median([r["corr"] for r in rows])),
            "plain_in_top_industries": float(np.median([x[2] for x in lg])),
            "eligible_in_top_industries": float(np.median([x[3] for x in lg])),
            "sic_coverage": float(np.median([x[4] for x in lg])),
            "top_industry_months": {i: int(c) for i, c in tops.items()}, "months": len(lg),
            "runs": [{"k": r["k"], **{n: r[n]["Sharpe"] for n in NAMES}, **{"dd_" + n: r[n]["Max drawdown"] for n in NAMES}} for r in rows]}
    out = {"round": 48, "gate": gate, "window": None}
    if gate["passes"]:
        a, z = WINDOW
        spmo = F["SPMO"].dropna()
        j = R5.judge([R12.grow(x["ind"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])
        gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
        wchecks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
                   (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
        out["window"] = {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": wchecks, "passes": all(wchecks.values()),
                         "plain_median": R5.judge([R12.grow(x["plain"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])["median"],
                         "spmo": R5.stats(spmo.loc[a:z], rf)}
    out["passes"] = gate["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round48.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round48.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 48: winners in winning industries", "",
             f"## Gate, 2006-01 to 2015-09 (daily, PIT S&P 500, 0.15% per side): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown | Turnover/yr | Sharpe 2006-10 | Sharpe 2011-15 |",
             "|---|---|---|---|---|---|---|---|"]
    for n, lab in NAMES.items():
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} | "
                     f"{pct(g['turnover'][n])} | {g['halves'][n][0]:.2f} | {g['halves'][n][1]:.2f} |")
    tops = ", ".join(f"{i} {c}" for i, c in g["top_industry_months"].items())
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2006-2010 "
              f"{g['half_gain'][0]:+.2f}, 2011-2015 {g['half_gain'][1]:+.2f}",
              f"- Daily return correlation with the comparison {g['corr']:.2f}",
              f"- Decision day 1: median {g['plain_in_top_industries']:.0f} of the plain top 100 already in the top-4 industries; "
              f"median {g['eligible_in_top_industries']:.0f} eligible members in them; SIC coverage of eligible members {pct(g['sic_coverage'])}",
              f"- Months each industry was in the top 4 (of {g['months']}): {tops}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
        for lab, m in (("SPMO", w["spmo"]), ("Winners in winning industries (median of 5 schedules)", w["median"]["full"]),
                       ("Plain top 100 (info, median)", w["plain_median"]["full"])):
            lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
        lines += ["", f"- Sharpe gap vs SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher on "
                  f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"fetch": cmd_fetch, "run": cmd_run}[sys.argv[1]]()
