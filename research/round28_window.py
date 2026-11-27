"""Round 28 ungraded window look (2026-10-02, user request "show avoid list vs spmo since 2015"), built to the round 28
pre-registration's window rule (journey/journey.yaml, "Round 28 pre-registered"). The gate failed, so this is not
graded and cannot change the verdict.

Rule: point-in-time S&P 500 members, weighted by point-in-time market cap, excluding the bottom quartile by operating
profitability (SEC OperatingIncomeLoss / StockholdersEquity) and the top quartile by asset growth (SEC Assets, year
over year). Data usable 90 days after the period end. Re-formed once a year on trading day k (1-5) of July, traded at
the next close as in round 12, weights drifting in between, 0.15% per side. Daily 2015-10-13 to 2026-09-29 vs SPMO.
Details the pre-registration left open, fixed here before running:
  - For a July formation in year Y the data are the calendar-year Y-1 SEC frames (annual for operating income,
    year-end for equity and assets; asset growth = CY Y-1 vs CY Y-2).
  - Members missing a measure, or with equity <= 0, are not ranked on that measure and are kept.
  - Missing or implausible caps (more than 8x from the dollar-volume prediction) use round 6's dollar-volume
    prediction.
  - A held stock that stops trading earns 0 until the next formation (kept as cash), as in round 12.
  - Info: the same construction without exclusions (all members), to compare with SPY.

  .venv/bin/python research/round28_window.py run         as run (round 6 cap rule)
  .venv/bin/python research/round28_window.py run-fixed   same-night cap-rule fix (see caps_on)
"""
import json
import math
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
from data import pit_eligible, risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
COST, WINDOW = 0.0015, ("2015-10-13", "2026-09-29")
UA = "MomentumAgentResearch/1.0 personal research script"
FRAMES = D / "round28_frames.pkl"
YEARS = range(2013, 2026)
OUTLIER = math.log(8)
LAG = pd.Timedelta(days=90)


def fetch_frames():
    if FRAMES.exists():
        return pd.read_pickle(FRAMES)
    rows = []
    for tag, per in (("OperatingIncomeLoss", "CY{y}"), ("StockholdersEquity", "CY{y}Q4I")):
        for y in YEARS:
            url = f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{per.format(y=y)}.json"
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                js = json.load(r)
            rows += [{"tag": tag, "year": y, "cik": int(x["cik"]), "end": x["end"], "val": float(x["val"])} for x in js["data"]]
            time.sleep(0.25)
    df = pd.DataFrame(rows)
    pd.to_pickle(df, FRAMES)
    return df


def fundamentals():
    """{(cik, year): {'oi', 'oi_end', 'eq', 'eq_end', 'assets', 'a_end'}} from the SEC frames."""
    f = fetch_frames()
    a = pd.read_pickle(D / "round7_fundamentals.pkl")
    a = a[a["tag"] == "Assets"].copy()
    a["year"] = a["period"].str.slice(2, 6).astype(int)
    a = a.rename(columns={"val": "assets"})[["cik", "year", "end", "assets"]]
    out = {}
    for (tag, key), g in ((("OperatingIncomeLoss", "oi"), f[f["tag"] == "OperatingIncomeLoss"]),
                          (("StockholdersEquity", "eq"), f[f["tag"] == "StockholdersEquity"]),
                          (("Assets", "assets"), a.rename(columns={"assets": "val"}))):
        for r in g.sort_values("end").itertuples():
            d = out.setdefault((int(r.cik), int(r.year)), {})
            d[key], d[key + "_end"] = float(r.val), pd.Timestamp(r.end)
    return out


def measures(fund, ciks, d):
    """Operating profitability and asset growth known on date d (calendar-year frames of the prior year)."""
    y = d.year - 1
    best = None
    for c in ciks:
        x, p = fund.get((c, y), {}), fund.get((c, y - 1), {})
        op = ag = None
        if "oi" in x and "eq" in x and x["eq"] > 0 and x["oi_end"] + LAG <= d and x["eq_end"] + LAG <= d:
            op = x["oi"] / x["eq"]
        if x.get("assets", 0) > 0 and p.get("assets", 0) > 0 and x["assets_end"] + LAG <= d:
            ag = x["assets"] / p["assets"] - 1
        score = (op is not None) + (ag is not None)
        if best is None or score > best[0]:
            best = (score, op, ag)
    return (best[1], best[2]) if best else (None, None)


def caps_on(d, members, cap_raw, dv, rule="round6"):
    """rule "round6" (as run): replace caps more than 8x from the dollar-volume prediction in either direction.
    rule "fixed" (same-night fix): replace only caps more than 8x ABOVE it (filing-unit errors such as PKG's $12T);
    a cap far below the prediction belongs to a heavily traded stock (TSLA, AMD, SMCI in 2024) and is kept."""
    c = cap_raw.loc[d].reindex(members) if d in cap_raw.index else pd.Series(np.nan, index=members)
    v = dv.loc[d].reindex(members)
    ok = c.notna() & (c > 0) & v.notna() & (v > 0)
    x, y = np.log(v[ok]), np.log(c[ok])
    b, a = np.polyfit(x, y, 1)
    good = ok.copy()
    resid = y - (a + b * x)
    good[ok] = ((resid.abs() <= OUTLIER) if rule == "round6" else (resid <= OUTLIER)).to_numpy()
    pred = np.exp(a + b * np.log(v.where(v > 0)))
    return c.where(good, pred).dropna()


def formations(S, fund, cik, cap_raw, dv, k, rule="round6"):
    """{decision date: (avoid-list weights, all-member weights, coverage row)} for July of each year."""
    close = S["close"]
    dates = close.index
    md = month_day(dates)
    members_of = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    out = {}
    for i, d in enumerate(dates):
        if d.month != 7 or md[i] != k or d < pd.Timestamp("2015-07-01"):
            continue
        mem = [t for t in members_of(d) if t in close.columns and pd.notna(close.iat[i, close.columns.get_loc(t)])]
        cap = caps_on(d, mem, cap_raw, dv, rule)
        mem = [t for t in mem if t in cap.index]
        ms = {t: measures(fund, cik.get(t, ()), d) for t in mem}
        op = pd.Series({t: v[0] for t, v in ms.items() if v[0] is not None}, dtype=float)
        ag = pd.Series({t: v[1] for t, v in ms.items() if v[1] is not None}, dtype=float)
        drop = set(op[op <= op.quantile(0.25)].index) | set(ag[ag >= ag.quantile(0.75)].index)
        keep = [t for t in mem if t not in drop]
        w_keep = cap[keep] / cap[keep].sum()
        w_all = cap[mem] / cap[mem].sum()
        out[d] = (w_keep, w_all, {"date": str(d.date()), "members": len(mem), "with_op": len(op), "with_ag": len(ag),
                                  "excluded": len(drop), "kept_cap_share": float(cap[keep].sum() / cap[mem].sum())})
    return out


def simulate(close, chosen):
    """Daily net returns of cap weights set at the close after each decision; weights drift in between."""
    cols = list(close.columns)
    pos = {t: j for j, t in enumerate(cols)}
    R = close.pct_change(fill_method=None).fillna(0.0).to_numpy()
    w, pending, out = None, None, {}
    for i, d in enumerate(close.index):
        day = None
        if w is not None:
            day = float(w @ R[i])
            w = w * (1 + R[i]) / (1 + day)
        if pending is not None:
            new = np.zeros(len(cols))
            new[[pos[t] for t in pending.index]] = pending.to_numpy()
            moved = float(np.abs(new - (w if w is not None else 0.0)).sum())
            day = (1 + (day or 0.0)) * (1 - COST * moved) - 1
            w, pending = new, None
        if day is not None:
            out[d] = day
        if d in chosen:
            pending = chosen[d]
    return pd.Series(out)


def grow(r):
    return (1 + r).cumprod() * 100_000


def run(rule="round6"):
    S = R1.inputs()
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    spmo = F["SPMO"].dropna()
    fund, cik = fundamentals(), pd.read_pickle(D / "round6_cik.pkl")
    cap_raw = pd.read_pickle(D / "round6_caps_raw.pkl")
    dv = (S["close"] * S["volume"]).rolling(252, min_periods=126).mean()
    a, z = WINDOW
    curves, uni, cover = [], [], []
    for k in R5.DAYS:
        f = formations(S, fund, cik, cap_raw, dv, k, rule)
        if k == 1:
            cover = [v[2] for v in f.values()]
        r_keep = simulate(S["close"], {d: v[0] for d, v in f.items()}).loc[a:z]
        r_all = simulate(S["close"], {d: v[1] for d, v in f.items()}).loc[a:z]
        curves.append(grow(r_keep))
        uni.append(grow(r_all))
    j = R5.judge(curves, spmo, rf, [[k] for k in R5.DAYS])
    ju = R5.judge(uni, spmo, rf, [[k] for k in R5.DAYS])
    gap = {p: j["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in j["runs"]])) for p in ("full", "to_2025")}
    checks = {f"{p}_{c}": bool(ok) for p in ("full", "to_2025") for c, ok in
              (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", j["tests"][p]["sharpe_wins"] >= 4),
               ("dd_no_deeper", j["tests"][p]["drawdown_pass"]))}
    spy = F["SPY"].loc[a:z].dropna()
    r_uni, r_spy = uni[0].pct_change().dropna(), spy.pct_change().dropna()
    both = r_uni.index.intersection(r_spy.index)
    yearly = {}
    for name, c in (("avoid_k1", curves[0]), ("all_members_k1", uni[0]), ("SPMO", spmo.loc[a:z]), ("SPY", spy)):
        ye = c.groupby(c.index.year).last()
        prev = pd.concat([pd.Series([c.iloc[0]], index=[c.index[0].year - 1]), ye.iloc[:-1]])
        yearly[name] = {str(y): float(ye[y] / prev.iloc[n] - 1) for n, y in enumerate(ye.index)}
    out = {"median": j["median"], "gap": gap, "tests": j["tests"], "checks": checks, "passes": all(checks.values()),
           "all_members_median": ju["median"], "spmo": R5.stats(spmo.loc[a:z], rf), "spy": R5.stats(spy, rf),
           "per_schedule": [{"k": k, **R5.stats(c, rf)} for k, c in zip(R5.DAYS, curves)],
           "coverage_k1": cover, "check_all_members_vs_spy": {"corr": float(r_uni[both].corr(r_spy[both])),
                                                               "cagr_all": R5.stats(uni[0], rf)["CAGR"], "cagr_spy": R5.stats(spy, rf)["CAGR"]},
           "max_abs_daily_avoid_k1": float(curves[0].pct_change().abs().max()), "yearly": yearly}
    out["rule"] = rule
    out["all_members_minus_spy_by_year"] = {y: out["yearly"]["all_members_k1"][y] - out["yearly"]["SPY"].get(y, float("nan"))
                                            for y in out["yearly"]["all_members_k1"]}
    name = "round28_window_look.json" if rule == "round6" else "round28_window_look_fixed.json"
    (RESULTS / name).write_text(json.dumps(R1.clean(out), indent=1))
    return out


if __name__ == "__main__":
    o = run("fixed" if sys.argv[1:] == ["run-fixed"] else "round6")
    print(json.dumps(R1.clean({k: v for k, v in o.items() if k not in ("tests",)}), indent=1)[:6000])
