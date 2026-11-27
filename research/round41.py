"""Round 41 (2026-10-07, nightly lab): R&D-heavy winners (journey/journey.yaml, "Round 41 pre-registered").

On trading day k (1..5) of each month: point-in-time S&P 500 members (close >= $5, >= 273 days of history). Take the
top 200 by risk-adjusted 12-1 momentum and hold the 100 with the highest R&D / total assets (SEC frames, latest
calendar year usable 90 days after period end, else the year before; no R&D on file = 0; ties broken by momentum
rank). Round 12's harness (equal weight, next-close fills, drifting weights, 0.15% per side). Comparison: top 100 by
risk-adjusted 12-1. Info: the other 100 of the pool.
  Gate 2010-07-01..2015-09-30 (round 31's joined prices and halves): median Sharpe >= plain + 0.05, median worst
  drawdown no deeper, median gain > 0 in 2010-07..2013-02 and 2013-03..2015-09.
  Window 2015-10-13..2026-09-29 only if the gate passes (frames through 2025 would be fetched then).

  .venv/bin/python research/round41.py run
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
UA = "MomentumAgentResearch/1.0 personal research script"
FR41 = D / "round41_frames.pkl"
N, POOL = 100, 200
LAG = pd.Timedelta(days=90)
GATE = ("2010-07-01", "2015-09-30")
HALVES = [("2010-07-01", "2013-02-28"), ("2013-03-01", "2015-09-30")]
RD_TAGS = ("ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost")
NAMES = {"rd": "Top 200 winners, the 100 with the highest R&D / assets",
         "plain": "Top 100 by risk-adjusted 12-1 momentum (comparison)",
         "low": "The same pool's other 100 (info)"}


def fetch():
    if FR41.exists():
        return pd.read_pickle(FR41)
    jobs = [(t, f"CY{y}") for t in RD_TAGS for y in range(2008, 2015)] + [("Assets", f"CY{y}Q4I") for y in range(2008, 2015)]
    rows, missing = [], []
    for tag, per in jobs:
        url = f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{per}.json"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                js = json.load(r)
        except urllib.error.HTTPError as e:
            missing.append(f"{tag} {per}: HTTP {e.code}")
            continue
        rows += [{"tag": tag, "year": int(per[2:6]), "cik": int(x["cik"]), "end": x["end"], "val": float(x["val"])} for x in js["data"]]
        time.sleep(0.25)
    df = pd.DataFrame(rows)
    df.attrs["missing"] = missing
    pd.to_pickle(df, FR41)
    return df


def fundamentals(f):
    out = {}
    for r in f.sort_values("end").itertuples():
        d = out.setdefault((int(r.cik), int(r.year)), {})
        k = "assets" if r.tag == "Assets" else ("rd" if r.tag == RD_TAGS[0] else "rd_alt")
        d[k], d[k + "_end"] = float(r.val), pd.Timestamp(r.end)
    return out


def intensity(fund, ciks, d):
    """R&D / assets on date d (calendar year d-1, then d-2); 0.0 when assets are on file but no R&D; None if no assets."""
    for y in (d.year - 1, d.year - 2):
        for c in ciks:
            x = fund.get((c, y), {})
            if x.get("assets", 0) > 0 and x["assets_end"] + LAG <= d:
                for k in ("rd", "rd_alt"):
                    if k in x and x[k + "_end"] + LAG <= d:
                        return max(x[k], 0.0) / x["assets"]
                return 0.0
    return None


def picks(P, members, k, fund, cik):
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
        rd = {t: intensity(fund, cik.get(t, ()), d) for t in pool}
        val = pd.Series({t: (v or 0.0) for t, v in rd.items()})
        order = sorted(pool, key=lambda t: (-val[t], pool.index(t)))   # highest R&D first, ties by momentum rank
        out["rd"][d], out["low"][d] = order[:N], order[N:]
        cov.append({"date": str(d.date()), "with_assets": sum(v is not None for v in rd.values()),
                    "with_rd": int((val > 0).sum()), "pool": len(pool)})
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
    frames = fetch()
    fund, cik = fundamentals(frames), pd.read_pickle(D / "round6_cik.pkl")
    runs, cover = [], []
    for k in R5.DAYS:
        ch, cov = picks(P, members, k, fund, cik)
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
        row["corr"] = float(x["rd"].loc[GATE[0]:GATE[1]].corr(x["plain"].loc[GATE[0]:GATE[1]]))
        rows.append(row)
    med = {n: {m: float(np.median([r[n][m] for r in rows])) for m in ("CAGR", "Sharpe", "Max drawdown", "Volatility")} for n in NAMES}
    half_gain = [float(np.median([r["halves_rd"][j] - r["halves_plain"][j] for r in rows])) for j in range(2)]
    checks = {"sharpe>=plain+0.05": med["rd"]["Sharpe"] >= med["plain"]["Sharpe"] + 0.05,
              "dd_no_deeper": med["rd"]["Max drawdown"] >= med["plain"]["Max drawdown"],
              "gain_both_halves": all(g > 0 for g in half_gain)}
    gc = [c for c in cover if GATE[0] <= c["date"] <= GATE[1]]
    gate = {"span": list(GATE), "median": med, "half_gain": half_gain, "checks": checks, "passes": all(checks.values()),
            "wins": int(sum(r["rd"]["Sharpe"] > r["plain"]["Sharpe"] for r in rows)),
            "turnover": {n: float(np.median([r["turnover_" + n] for r in rows])) for n in NAMES},
            "halves": {n: [float(np.median([r["halves_" + n][j] for r in rows])) for j in range(2)] for n in NAMES},
            "corr": float(np.median([r["corr"] for r in rows])),
            "coverage_median": {key: float(np.median([c[key] for c in gc])) for key in ("pool", "with_assets", "with_rd")},
            "frames_missing": frames.attrs.get("missing", []),
            "runs": [{"k": r["k"], **{n: r[n]["Sharpe"] for n in NAMES}, **{"dd_" + n: r[n]["Max drawdown"] for n in NAMES}} for r in rows]}
    out = {"round": 41, "gate": gate, "window": None,
           "window_note": None if not gate["passes"] else "gate passed: fetch frames through 2025 and add the window run"}
    out["passes"] = False if not gate["passes"] else None
    (RESULTS / "round41.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round41.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g = o["gate"]
    c = g["coverage_median"]
    lines = ["# Round 41: R&D-heavy winners", "",
             f"## Gate, 2010-07 to 2015-09 (daily, PIT S&P 500, 0.15% per side): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio (medians over decision days 1-5) | CAGR | Sharpe | Volatility | Worst drawdown | Turnover/yr | Sharpe 2010-13 | Sharpe 2013-15 |",
             "|---|---|---|---|---|---|---|---|"]
    for n, lab in NAMES.items():
        m = g["median"][n]
        lines.append(f"| {lab} | {pct(m['CAGR'])} | {m['Sharpe']:.2f} | {pct(m['Volatility'])} | {pct(m['Max drawdown'])} | "
                     f"{pct(g['turnover'][n])} | {g['halves'][n][0]:.2f} | {g['halves'][n][1]:.2f} |")
    lines += ["", f"- Higher Sharpe than the comparison on {g['wins']} of 5 schedules; median Sharpe gain 2010-07..2013-02 "
              f"{g['half_gain'][0]:+.2f}, 2013-03..2015-09 {g['half_gain'][1]:+.2f}",
              f"- Coverage (median per month, schedule 1): pool {c['pool']:.0f}, with assets on file {c['with_assets']:.0f}, "
              f"with R&D > 0 {c['with_rd']:.0f}" + (f"; frames missing: {', '.join(g['frames_missing'])}" if g["frames_missing"] else ""),
              f"- Daily return correlation with the comparison {g['corr']:.2f}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()), ""]
    if not g["passes"]:
        lines += ["## Window, 2015-10 to 2026-09: not run (the gate failed, as pre-registered)", "",
                  "**Overall: does not pass** (needs the gate and the window)."]
    else:
        lines += ["## Window: pending (gate passed; frames through 2025 to be fetched)"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
