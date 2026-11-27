"""Round 31 (2026-10-02, third of four rounds the user asked for in a row): momentum minus the avoid list
(journey/journey.yaml, "Round 31 pre-registered").

On trading day k (1-5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history). Drop the
bottom quartile by operating profitability (SEC OperatingIncomeLoss / StockholdersEquity, equity > 0) and the top
quartile by asset growth (SEC Assets, year over year), quartiles among members with data, latest calendar-year frames
usable 90 days after period end, and keep members without data. Hold the top 100 of the rest by risk-adjusted 12-1
momentum (round 12's harness: equal weight from the next close, drifting, 0.15% per side). Comparison: plain top 100.
  Gate 2010-07-01..2015-09-30 (round 11 closes to 2013-06-28, round 1 inputs after): median Sharpe >= plain + 0.05,
  median worst drawdown no deeper, median gain > 0 in 2010-07..2013-02 and 2013-03..2015-09.
  Window 2015-10-13..2026-09-29 (only if the gate passes): vs SPMO, the standard window bar.

  .venv/bin/python research/round31.py run
"""
import json
import sys
import time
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
from data import risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
UA = "MomentumAgentResearch/1.0 personal research script"
FR31 = D / "round31_frames.pkl"
GATE = ("2010-07-01", "2015-09-30")
HALVES = [("2010-07-01", "2013-02-28"), ("2013-03-01", "2015-09-30")]
WINDOW = ("2015-10-13", "2026-09-29")
CUT = pd.Timestamp("2013-06-28")
LAG = pd.Timedelta(days=90)
N = 100


def fetch():
    if FR31.exists():
        return pd.read_pickle(FR31)
    jobs = ([("OperatingIncomeLoss", f"CY{y}") for y in range(2008, 2013)] +
            [("StockholdersEquity", f"CY{y}Q4I") for y in range(2008, 2013)] +
            [("Assets", f"CY{y}Q4I") for y in range(2008, 2012)])
    rows = []
    for tag, per in jobs:
        url = f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{per}.json"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
            js = json.load(r)
        rows += [{"tag": tag, "year": int(per[2:6]), "cik": int(x["cik"]), "end": x["end"], "val": float(x["val"])} for x in js["data"]]
        time.sleep(0.25)
    df = pd.DataFrame(rows)
    pd.to_pickle(df, FR31)
    return df


def fundamentals():
    a = pd.read_pickle(D / "round7_fundamentals.pkl")
    a = a[a["tag"] == "Assets"].copy()
    a["year"] = a["period"].str.slice(2, 6).astype(int)
    f = pd.concat([fetch(), pd.read_pickle(D / "round28_frames.pkl"), a[["tag", "year", "cik", "end", "val"]]])
    key = {"OperatingIncomeLoss": "oi", "StockholdersEquity": "eq", "Assets": "assets"}
    out = {}
    for r in f.sort_values("end").itertuples():
        d = out.setdefault((int(r.cik), int(r.year)), {})
        k = key[r.tag]
        d[k], d[k + "_end"] = float(r.val), pd.Timestamp(r.end)
    return out


def measures(fund, ciks, d):
    """Latest usable operating profitability and asset growth on date d (calendar years d-1, then d-2)."""
    op = ag = None
    for y in (d.year - 1, d.year - 2):
        for c in ciks:
            x, p = fund.get((c, y), {}), fund.get((c, y - 1), {})
            if op is None and "oi" in x and "eq" in x and x["eq"] > 0 and x["oi_end"] + LAG <= d and x["eq_end"] + LAG <= d:
                op = x["oi"] / x["eq"]
            if ag is None and x.get("assets", 0) > 0 and p.get("assets", 0) > 0 and x["assets_end"] + LAG <= d:
                ag = x["assets"] / p["assets"] - 1
    return op, ag


def close_panel(S, G):
    g, s = G["close"].loc[:CUT], S["close"].loc[S["close"].index > CUT]
    cols = sorted(set(g.columns) | set(s.columns))
    return pd.concat([g.reindex(columns=cols), s.reindex(columns=cols)])


def picks(P, members, k, fund, cik, avoid):
    close = P["close"]
    md = month_day(close.index)
    out, cov = {}, []
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252 or d < pd.Timestamp("2010-06-01"):
            continue
        mem = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][mem] for x in ("close", "mom", "sig", "hist")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) < 200:
            continue
        score = (row["mom"] / row["sig"]).sort_values(ascending=False)
        if avoid:
            ms = {t: measures(fund, cik.get(t, ()), d) for t in mem}
            op = pd.Series({t: v[0] for t, v in ms.items() if v[0] is not None}, dtype=float)
            ag = pd.Series({t: v[1] for t, v in ms.items() if v[1] is not None}, dtype=float)
            drop = set(op[op <= op.quantile(0.25)].index) | set(ag[ag >= ag.quantile(0.75)].index)
            top_plain = set(score.index[:N])
            score = score[[t for t in score.index if t not in drop]]
            cov.append({"date": str(d.date()), "members": len(mem), "with_op": len(op), "with_ag": len(ag), "dropped": len(drop),
                        "dropped_from_plain_top100": len(top_plain & drop)})
        out[d] = list(score.index[:N])
    return out, cov


def stats_span(r, rf, a, z):
    return R5.stats(R12.grow(r.loc[a:z]), rf)


def run():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = close_panel(S, G)
    P = R12.panels(close)
    members = S["by_index"]["sp500"].members_on
    fund, cik = fundamentals(), pd.read_pickle(D / "round6_cik.pkl")
    runs, cover = [], []
    for k in R5.DAYS:
        ch_a, cov = picks(P, members, k, fund, cik, True)
        ch_p, _ = picks(P, members, k, fund, cik, False)
        ra, ta = R12.simulate(close, ch_a)
        rp, tp = R12.simulate(close, ch_p)
        if k == 1:
            cover = cov
        runs.append({"k": k, "avoid": ra, "plain": rp, "turn_avoid": ta, "turn_plain": tp})
    rows = []
    for x in runs:
        row = {"k": x["k"], "avoid": stats_span(x["avoid"], rf, *GATE), "plain": stats_span(x["plain"], rf, *GATE)}
        for j, (a, z) in enumerate(HALVES):
            row[f"half{j + 1}"] = stats_span(x["avoid"], rf, a, z)["Sharpe"] - stats_span(x["plain"], rf, a, z)["Sharpe"]
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in ("avoid", "plain")}
    half_gain = [float(np.median([r[f"half{j + 1}"] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["avoid"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["avoid"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    gcov = [c for c in cover if GATE[0] <= c["date"] <= GATE[1]]
    gate = {"median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["avoid"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "runs": [{"k": r["k"], "avoid_sharpe": r["avoid"]["Sharpe"], "plain_sharpe": r["plain"]["Sharpe"]} for r in rows],
            "coverage_median": {k: float(np.median([c[k] for c in gcov])) for k in ("members", "with_op", "with_ag", "dropped", "dropped_from_plain_top100")}}
    out = {"round": 31, "gate": gate, "window": None}
    if gate["passes"]:
        a, z = WINDOW
        spmo = F["SPMO"].dropna()
        curves = [R12.grow(x["avoid"].loc[a:z]) for x in runs]
        j = R5.judge(curves, spmo, rf, [[k] for k in R5.DAYS])
        gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
        wchecks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
                   (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
        out["window"] = {"median": j["median"], "gap": gap, "checks": wchecks, "passes": all(wchecks.values()),
                         "plain_median": R5.judge([R12.grow(x["plain"].loc[a:z]) for x in runs], spmo, rf, [[k] for k in R5.DAYS])["median"],
                         "spmo": R5.stats(spmo.loc[a:z], rf)}
    out["passes"] = gate["passes"] and bool(out["window"] and out["window"]["passes"])
    (RESULTS / "round31.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round31.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    row = lambda lab, x: f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |"  # noqa: E731
    c = g["coverage_median"]
    lines = ["# Round 31: momentum minus the avoid list", "",
             f"## Gate, 2010-07 to 2015-09 (daily, PIT S&P 500, 0.15% per side): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|",
             row("Top 100 momentum minus the avoid list", g["median"]["avoid"]), row("Plain top 100 momentum", g["median"]["plain"]), "",
             f"- Higher Sharpe than plain on {g['wins']} of 5 schedules; median gain 2010-07..2013-02 {g['half_gain'][0]:+.2f}, "
             f"2013-03..2015-09 {g['half_gain'][1]:+.2f}",
             f"- Coverage (median per month): {c['members']:.0f} members, {c['with_op']:.0f} with profitability data, {c['with_ag']:.0f} with "
             f"asset growth, {c['dropped']:.0f} dropped, of which {c['dropped_from_plain_top100']:.0f} were in the plain top 100",
             "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if w is None:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", ""]
    else:
        lines += [f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
                  "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|",
                  row("SPMO", w["spmo"]), row("Momentum minus the avoid list (median)", w["median"]["full"]),
                  row("Plain top 100 (info, median)", w["plain_median"]["full"]), "",
                  f"- Sharpe gap vs SPMO {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f})",
                  "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), ""]
    lines.append(f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window).")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": run}[sys.argv[1]]()
