"""Round 49 (2026-10-10, nightly lab): winners that are not issuing stock (journey/journey.yaml, "Round 49 pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history). Take the
top 200 by risk-adjusted 12-1 momentum and hold the 100 with the lowest 12-month share-count growth (shares on the day
/ shares 252 trading days earlier - 1; round 6's split-adjusted SEC share panel, frames for 2009-2013 added; no figure =
the pool's median, ties by momentum rank). Round 12's harness (equal weight, next-close fills, drifting weights, 0.15%
per side). Comparison: top 100 by risk-adjusted 12-1. Info: the pool's other 100.
  Gate 2010-07-01..2015-09-30 (round 41's joined prices and halves): median Sharpe >= plain + 0.05, median worst
  drawdown no deeper, median gain > 0 in 2010-07..2013-02 and 2013-03..2015-09.
  Window 2015-10-13..2026-09-29 only if the gate passes.

  .venv/bin/python research/round49.py fetch
  .venv/bin/python research/round49.py run
"""
import json
import shutil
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
import round6 as R6  # noqa: E402
import round12 as R12  # noqa: E402
from round31 import close_panel  # noqa: E402
from data import risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
UA = "MomentumAgentResearch/1.0 personal research script"
FR49, SHIM = D / "round49_frames.pkl", D / "round49_shim"
N, POOL = 100, 200
GATE = ("2010-07-01", "2015-09-30")
WINDOW = ("2015-10-13", "2026-09-29")
HALVES = [("2010-07-01", "2013-02-28"), ("2013-03-01", "2015-09-30")]
NAMES = {"low": "Top 200 winners, the 100 with the lowest share-count growth",
         "plain": "Top 100 by risk-adjusted 12-1 momentum (comparison)",
         "high": "The same pool's other 100 (heavier issuers, info)"}


def cmd_fetch():
    old = pd.read_pickle(D / "round6_frames.pkl")
    jobs = []
    for y in range(2009, 2014):
        for q in (1, 2, 3, 4):
            jobs.append(("dei", R6.DEI, "shares", f"CY{y}Q{q}I"))
        jobs += [("us-gaap", R6.DIL, "shares", f"CY{y}Q{q}") for q in (1, 2, 3)] + [("us-gaap", R6.DIL, "shares", f"CY{y}")]
    rows, missing = [], []
    for tax, tag, unit, per in jobs:
        url = f"https://data.sec.gov/api/xbrl/frames/{tax}/{tag}/{unit}/{per}.json"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                js = json.load(r)
        except urllib.error.HTTPError as e:
            missing.append(f"{tag} {per}: HTTP {e.code}")
            continue
        rows += [{"tag": tag, "period": per, "cik": int(x["cik"]), "name": x.get("entityName"), "start": x.get("start"),
                  "end": x["end"], "val": float(x["val"]), "accn": x.get("accn")} for x in js["data"]]
        time.sleep(0.25)
    new = pd.DataFrame(rows)
    allf = pd.concat([old, new], ignore_index=True).drop_duplicates(["cik", "tag", "end"], keep="first")
    allf.attrs["missing"] = missing
    pd.to_pickle(allf, FR49)
    print(f"{len(new)} new rows, {len(allf)} total, {len(missing)} frames missing: {missing}")


def growth_panel(dates):
    SHIM.mkdir(exist_ok=True)
    for f in ("round6_cik.pkl", "round6_splits.pkl"):
        if not (SHIM / f).exists():
            shutil.copy(D / f, SHIM / f)
    if not (SHIM / "round6_frames.pkl").exists():
        shutil.copy(FR49, SHIM / "round6_frames.pkl")
    R6.D = SHIM
    shares, _ = R6.shares_panel(dates)
    return shares / shares.shift(252) - 1


def picks(P, members, k, growth):
    close = P["close"]
    md = month_day(close.index)
    out, cov = {n: {} for n in NAMES}, []
    for i, d in enumerate(close.index):
        if md[i] != k or i < 252 or d < pd.Timestamp("2010-06-01"):
            continue
        m = [t for t in members(d) if t in close.columns]
        row = pd.DataFrame({x: P[x].iloc[i][m] for x in ("close", "mom", "sig", "hist")})
        row = row[(row["close"] >= 5) & (row["hist"] >= 273) & row["mom"].notna() & (row["sig"] > 0)]
        if len(row) < POOL:
            continue
        score = (row["mom"] / row["sig"]).sort_values(ascending=False)
        out["plain"][d] = list(score.index[:N])
        pool = list(score.index[:POOL])
        g = growth.iloc[i].reindex(pool)
        g = g.where(np.isfinite(g))
        have = int(g.notna().sum())
        g = g.fillna(g.median() if have else 0.0)
        order = sorted(pool, key=lambda t: (g[t], pool.index(t)))      # lowest growth first, ties by momentum rank
        out["low"][d], out["high"][d] = order[:N], order[N:]
        cov.append({"date": str(d.date()), "pool": len(pool), "with_growth": have, "median_growth": float(g.median()),
                    "growth_low": float(g[order[:N]].median()), "growth_high": float(g[order[N:]].median())})
    return out, cov


def span(r, rf, a, z):
    return R5.stats(R12.grow(r.loc[a:z]), rf)


def cmd_run():
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = close_panel(S, G)
    P = R12.panels(close)
    members = S["by_index"]["sp500"].members_on
    growth = growth_panel(close.index)
    runs, cover = [], []
    for k in R5.DAYS:
        ch, cov = picks(P, members, k, growth)
        if k == 1:
            cover = cov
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
        row["corr"] = float(x["low"].loc[GATE[0]:GATE[1]].corr(x["plain"].loc[GATE[0]:GATE[1]]))
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in NAMES}
    half_gain = [float(np.median([r["halves_low"][j] - r["halves_plain"][j] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["low"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["low"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    gc = [c for c in cover if GATE[0] <= c["date"] <= GATE[1]]
    gate = {"span": list(GATE), "median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["low"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover": {n: float(np.median([r["turnover_" + n] for r in rows])) for n in NAMES},
            "halves": {n: [float(np.median([r["halves_" + n][j] for r in rows])) for j in range(2)] for n in NAMES},
            "corr": float(np.median([r["corr"] for r in rows])),
            "coverage_median": {key: float(np.median([c[key] for c in gc])) for key in
                                ("pool", "with_growth", "median_growth", "growth_low", "growth_high")},
            "runs": [{"k": r["k"], **{n: r[n]["Sharpe"] for n in NAMES}, **{"dd_" + n: r[n]["Max drawdown"] for n in NAMES}} for r in rows]}
    out = {"round": 49, "gate": gate, "window": None,
           "window_note": None if not gate["passes"] else "gate passed: add the window run (frames through 2025 needed)"}
    out["passes"] = False if not gate["passes"] else None
    (RESULTS / "round49.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round49.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g = o["gate"]
    c = g["coverage_median"]
    lines = ["# Round 49: winners that are not issuing stock", "",
             f"## Gate, 2010-07 to 2015-09 (daily, PIT S&P 500, 0.15% per side): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown | Turnover/yr | Sharpe 2010-13 | Sharpe 2013-15 |",
             "|---|---|---|---|---|---|---|---|"]
    for n, lab in NAMES.items():
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} | "
                     f"{pct(g['turnover'][n])} | {g['halves'][n][0]:.2f} | {g['halves'][n][1]:.2f} |")
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2010-07..2013-02 "
              f"{g['half_gain'][0]:+.2f}, 2013-03..2015-09 {g['half_gain'][1]:+.2f}",
              f"- Coverage (median per month, schedule 1): pool {c['pool']:.0f}, with a growth figure {c['with_growth']:.0f}; "
              f"12-month share growth: pool median {pct(c['median_growth'])}, kept 100 {pct(c['growth_low'])}, other 100 {pct(c['growth_high'])}",
              f"- Daily return correlation with the comparison {g['corr']:.2f}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if not g["passes"]:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", "",
                  "**Overall: does not pass** (needs the gate and the window)."]
    else:
        lines += ["## Window: pending (gate passed)"]
    return "\n".join(lines) + "\n"


def cmd_window():
    """Run once, after the gate passed: vs SPMO, standard window bar, plus share-growth sanity diagnostics."""
    S, G = R1.inputs(), pd.read_pickle(D / "round11_gate_prices.pkl")
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    close = close_panel(S, G)
    P = R12.panels(close)
    members = S["by_index"]["sp500"].members_on
    growth = growth_panel(close.index)
    runs, diag = [], None
    for k in R5.DAYS:
        ch, cov = picks(P, members, k, growth)
        x = {"k": k}
        for n in NAMES:
            x[n], x["turn_" + n] = R12.simulate(close, ch[n])
        runs.append(x)
        if k == 1:
            a, z = pd.Timestamp(WINDOW[0]), pd.Timestamp(WINDOW[1])
            held = [(d, t) for d, ts in ch["low"].items() if a <= d <= z for t in ts]
            gv = np.array([growth.at[d, t] if t in growth.columns else np.nan for d, t in held], dtype=float)
            wc = [c for c in cov if WINDOW[0] <= c["date"] <= WINDOW[1]]
            diag = {"holdings": len(held), "share_with_figure": float(np.isfinite(gv).mean()),
                    "share_below_-25pct": float(np.nanmean(gv < -0.25)), "share_below_-50pct": float(np.nanmean(gv < -0.50)),
                    "median_growth_kept": float(np.nanmedian(gv)),
                    "pool_with_growth_median": float(np.median([c["with_growth"] for c in wc]))}
    a, z = WINDOW
    spmo = F["SPMO"].dropna()
    cells = [[k] for k in R5.DAYS]
    j = R5.judge([R12.grow(x["low"].loc[a:z]) for x in runs], spmo, rf, cells)
    gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
    wchecks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
               (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
    jp = R5.judge([R12.grow(x["plain"].loc[a:z]) for x in runs], spmo, rf, cells)
    w = {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": wchecks, "passes": all(wchecks.values()),
         "plain_median": jp["median"], "spmo": R5.stats(spmo.loc[a:z], rf), "diagnostics": diag,
         "turnover_low": float(np.median([x["turn_low"].loc[a:z].sum() / 2 / (len(x["low"].loc[a:z]) / 252) for x in runs]))}
    out = json.loads((RESULTS / "round49.json").read_text())
    out["window"], out["passes"] = w, w["passes"]
    (RESULTS / "round49.json").write_text(json.dumps(R1.clean(out), indent=1))
    pct = lambda v: f"{v:.1%}"  # noqa: E731
    lines = ["", f"## Window, 2015-10-13 to 2026-09-29: {'PASSES' if w['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for lab, m in (("SPMO", w["spmo"]), ("Winners not issuing stock (median of 5 schedules)", w["median"]["full"]),
                   ("Plain top 100 (info, median)", w["plain_median"]["full"])):
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} |")
    lines += ["", f"- Sharpe gap vs SPMO: {gap['full']:+.2f} (through 2025 {gap['to_2025']:+.2f}); higher on {j['tests']['full']['sharpe_wins']} of 5 schedules",
              "- Checks: " + "; ".join(f"{k} {'✓' if v else '✗'}" for k, v in wchecks.items()),
              f"- Diagnostics (schedule 1 holdings): {json.dumps(diag)}", "",
              f"**Overall: {'passes' if w['passes'] else 'does not pass'}** (needs the gate and the window)."]
    md = (RESULTS / "round49.md").read_text().split("## Window: pending")[0].rstrip() + "\n" + "\n".join(lines) + "\n"
    (RESULTS / "round49.md").write_text(md)
    print("\n".join(lines))


if __name__ == "__main__":
    {"fetch": cmd_fetch, "run": cmd_run, "window": cmd_window}[sys.argv[1]]()
