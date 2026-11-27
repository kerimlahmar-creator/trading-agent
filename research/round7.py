"""Round 7 (2026-10-01): the four untested beat-SPMO candidates, judged against SPMO on 2016-07-01 to 2026-09-29
(journey/journey.yaml, "Round 7 pre-registered").

Stock pickers use round 6's construction unchanged (point-in-time S&P 500, top 100 by the score, kept while in the top
120, score transform x point-in-time market cap, max 9%, re-weighted twice a year on trading day 15, six schedules,
0.15% per side); only the score differs.
  #2 residual momentum   mean / std of the residuals for months t-12..t-2 from a 36-month regression (ending t-1) of
                         the stock's monthly return on SPY and its sector's equal-weighted return
  #3 quality-momentum    top half of gross profit / total assets (latest fiscal year, usable 90 days after year-end),
                         ranked on risk-adjusted 12-1 momentum
  #5 earnings + price    0.5 z(risk-adjusted 12-1) + 0.5 z(sum of 3-day returns minus SPY's around the last 4 earnings
                         8-Ks in the past 400 days; fewer than 2 = neutral)
  #4 factor-ETF rotation on trading day k (1-5) hold the 2 best of a fixed ETF list by 12-month return, each slot in
                         T-bills if its pick trails T-bills; switch at the next close
Pass: median Sharpe >= SPMO's + 0.05, higher Sharpe on >= 2/3 of schedules, median Sharpe from 2019-07 higher, median
worst drawdown no deeper, all again through 2025. "Beats SPMO" also needs a paired block-bootstrap p < 0.0125.

  .venv/bin/python research/round7.py run
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import round1 as R1  # noqa: E402
import round5 as R5  # noqa: E402
import round6 as R6  # noqa: E402
from data import pit_eligible, risk_free_daily  # noqa: E402
from strategy import _bounded_shares, month_day  # noqa: E402

D, RESULTS = HERE / "data", R1.RESULTS
OUT = RESULTS / "round7"
START = "2016-07-01"
COST, BLOCK, NBOOT, SEED, ALPHA = R5.COST, 6, 5000, 7, 0.05 / 4
INFO = {
    "r7_residual": ("#2 Residual momentum", "Momentum in what's left of a stock's returns after the market and its sector: the "
                    "11-month residual return's mean divided by its volatility, from a 36-month regression on SPY and the sector."),
    "r7_quality": ("#3 Quality-momentum", "Only the more profitable half of the index (gross profit / total assets from SEC "
                   "filings), ranked on risk-adjusted 12-1 momentum. Banks and others without gross-profit data are left out."),
    "r7_earnings": ("#5 Earnings + price momentum", "Half price momentum, half the stock's reaction to its last four earnings "
                    "reports (3-day return minus SPY's around each earnings 8-K)."),
    "r7_etf_rotation": ("#4 Factor-ETF rotation", "Each month, the 2 strongest of 10 factor and style ETFs (fixed list) by "
                        "12-month return, each in T-bills if it trails T-bills."),
}


# ---------------------------------------------------------------- shared stock-picker machinery

def targets(P, i, members, held, score, n=100, keep_rank=120, cap=0.09, cash=0.01):
    cols = [t for t in members if t in P["close"].columns]
    row = pd.DataFrame({k: P[k].iloc[i][cols] for k in ("close", "dv30", "size", "hist", "ok")})
    row["score"] = score.reindex(cols)
    e = row[(row["close"] >= 5) & (row["hist"] >= 273) & (row["dv30"] >= 20e6) & row["ok"].astype(bool)
            & row["size"].notna() & row["score"].notna()]
    x = e["score"]
    z = ((x - x.mean()) / x.std(ddof=0)).clip(-3, 3).sort_values(ascending=False)
    rank = pd.Series(np.arange(1, len(z) + 1), index=z.index)
    keep = sorted((t for t in held if t in rank.index and rank[t] <= keep_rank), key=lambda t: rank[t])[:n]
    chosen = keep + [t for t in z.index if t not in keep][: n - len(keep)]
    s = z[chosen].map(lambda v: 1 + v if v >= 0 else 1 / (1 - v))
    return pd.Series(_bounded_shares((s * e.loc[chosen, "size"]).to_dict(), 1 - cash, 0.0, cap))


def run_stock(S, P, months, score_fn, start=START):
    """round5.spmo_style with a pluggable score: score_fn(i, date) -> Series of scores by ticker."""
    dates, px = P["close"].index, P["px"]
    members = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    md = month_day(dates)
    i0 = dates.searchsorted(pd.Timestamp(start))
    shares, cash, held, pending, eq = pd.Series(0.0, index=px.columns), 100_000.0, set(), None, []
    for i in range(i0, len(dates)):
        p = px.iloc[i]
        if pending is not None:
            value = cash + float((shares * p).sum())
            new = (pending * value).reindex(px.columns).fillna(0.0)
            cost = float((new - shares * p).abs().sum()) * COST
            shares = (new / p).where(new > 0, 0.0).fillna(0.0)
            cash = value - float(new.sum()) - cost
            held, pending = set(new[new > 0].index), None
        eq.append(cash + float((shares * p).sum()))
        if i == i0 or (dates[i].month in months and md[i] == 15):
            pending = targets(P, i, members(dates[i]), held, score_fn(i, dates[i]))
    return pd.Series(eq, index=dates[i0:])


def plain(P):
    return lambda i, d: P["mom"].iloc[i] / P["sig"].iloc[i].where(P["sig"].iloc[i] > 0)


# ---------------------------------------------------------------- #2 residual momentum

def residual_scores(S, P, F):
    close = P["close"]
    mret = close.resample("ME").last().pct_change(fill_method=None)
    spy = F["SPY"].resample("ME").last().pct_change().reindex(mret.index)
    sector = S["sectors"].reindex(mret.columns)
    members = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    sec_ret = pd.DataFrame(index=mret.index, columns=sorted(sector.dropna().unique()), dtype=float)
    for m in mret.index:
        mem = [t for t in members(m) if t in mret.columns]
        r = mret.loc[m, mem]
        sec_ret.loc[m] = r.groupby(sector.reindex(mem)).mean()
    out = {}
    for k in range(36, len(mret.index)):
        t1 = mret.index[k]                       # last completed month; the window is months k-35 .. k
        win = mret.iloc[k - 35: k + 1]
        ok = win.notna().all()
        res = pd.Series(np.nan, index=mret.columns)
        for sec, cols in sector[ok[ok].index].groupby(sector[ok[ok].index]).groups.items():
            X = np.column_stack([np.ones(36), spy.iloc[k - 35: k + 1].to_numpy(), sec_ret[sec].iloc[k - 35: k + 1].to_numpy()])
            if not np.isfinite(X).all():
                continue
            Y = win[list(cols)].to_numpy()
            beta, *_ = np.linalg.lstsq(X, Y, rcond=None)
            e = (Y - X @ beta)[-12:-1]            # months t-12 .. t-2 (skip the latest month)
            res[list(cols)] = e.mean(axis=0) / e.std(axis=0, ddof=1)
        out[t1] = res
    tab = pd.DataFrame(out).T

    def fn(i, d):
        prior = tab.index[tab.index < d]
        return tab.loc[prior[-1]] if len(prior) else pd.Series(dtype=float)
    return fn, tab


# ---------------------------------------------------------------- #3 quality filter

def quality_scores(S, P):
    fund, cik = pd.read_pickle(D / "round7_fundamentals.pkl"), pd.read_pickle(D / "round6_cik.pkl")
    fund["end"] = pd.to_datetime(fund["end"])
    fund = fund.sort_values("end").drop_duplicates(["cik", "tag", "end"], keep="last")
    piv = fund.pivot_table(index=["cik", "end"], columns="tag", values="val", aggfunc="last")
    rev = piv.reindex(columns=["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]).bfill(axis=1).iloc[:, 0]
    cogs = piv.reindex(columns=["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"]).bfill(axis=1).iloc[:, 0]
    gp = piv.get("GrossProfit", pd.Series(np.nan, index=piv.index)).fillna(rev - cogs)
    annual = pd.DataFrame({"gp": gp}).dropna()
    assets = fund[fund["tag"] == "Assets"].set_index(["cik", "end"])["val"]
    rows = []
    for (c, end), g in annual["gp"].items():
        a = assets.loc[c] if c in assets.index.get_level_values(0) else None
        if a is None:
            continue
        near = a[(a.index >= end - pd.Timedelta(days=45)) & (a.index <= end + pd.Timedelta(days=45))]
        if len(near) and near.iloc[-1] > 0:
            rows.append({"cik": c, "end": end, "gpa": g / near.iloc[-1]})
    q = pd.DataFrame(rows)
    q["usable"] = q["end"] + pd.Timedelta(days=90)
    by_cik = {c: g.sort_values("usable") for c, g in q.groupby("cik")}
    t2c = {t: v for t, v in cik.items()}
    mom = plain(P)

    def gpa_on(d, tickers):
        out = {}
        for t in tickers:
            best = None
            for c in t2c.get(t, ()):
                g = by_cik.get(c)
                if g is None:
                    continue
                g = g[(g["usable"] <= d) & (g["end"] >= d - pd.Timedelta(days=550))]
                if len(g) and (best is None or g["end"].iloc[-1] > best[0]):
                    best = (g["end"].iloc[-1], g["gpa"].iloc[-1])
            if best:
                out[t] = best[1]
        return pd.Series(out, dtype=float)

    members = pit_eligible(S["membership"], {"universe": {"indices": ["sp500"]}}, S["by_index"])
    coverage = []

    def fn(i, d):
        mem = [t for t in members(d) if t in P["close"].columns]
        g = gpa_on(d, mem)
        coverage.append(len(g) / max(len(mem), 1))
        keep = g[g >= g.median()].index
        return mom(i, d).reindex(keep)
    return fn, coverage


# ---------------------------------------------------------------- #5 earnings reaction

def earnings_scores(S, P, F):
    ea, cik = pd.read_pickle(D / "round7_earnings_dates.pkl"), pd.read_pickle(D / "round6_cik.pkl")
    px, dates = P["px"], P["close"].index
    spy = F["SPY"].reindex(dates).ffill()
    ea["filed"] = pd.to_datetime(ea["filed"])
    events = {}
    for t, cs in cik.items():
        if t not in px.columns:
            continue
        fd = ea[ea["cik"].isin(cs)]["filed"].drop_duplicates().sort_values()
        rows = []
        for f in fd:
            j = dates.searchsorted(f)               # first trading day on or after the filing date
            if j < 2 or j + 1 >= len(dates):
                continue
            r = px[t].iloc[j + 1] / px[t].iloc[j - 2] - 1 - (spy.iloc[j + 1] / spy.iloc[j - 2] - 1)
            if np.isfinite(r):
                rows.append((dates[j + 1] + pd.Timedelta(days=1), f, r))   # usable the day after the window
        if rows:
            events[t] = pd.DataFrame(rows, columns=["usable", "filed", "ear"])
    mom = plain(P)

    def fn(i, d):
        ear = {}
        for t, e in events.items():
            g = e[(e["usable"] <= d) & (e["filed"] >= d - pd.Timedelta(days=400))].tail(4)
            if len(g) >= 2:
                ear[t] = g["ear"].sum()
        m = mom(i, d).dropna()
        z = lambda s: ((s - s.mean()) / s.std(ddof=0)).clip(-3, 3)  # noqa: E731
        ze = z(pd.Series(ear, dtype=float)).reindex(m.index).fillna(0.0)
        return 0.5 * z(m) + 0.5 * ze
    return fn, events


# ---------------------------------------------------------------- #4 factor-ETF rotation

def etf_rotation(E, rf, k, start=START):
    px = E.dropna(how="all")
    idx = px.index
    rets = px.pct_change().fillna(0.0)
    r12 = px / px.shift(252) - 1
    tb12 = np.exp(np.log1p(rf.reindex(idx).fillna(0.0)).rolling(252).sum()) - 1
    rfd = rf.reindex(idx).fillna(0.0)
    md = month_day(idx)
    hold, nxt, v, out = None, None, 100_000.0, []
    for t in range(len(idx)):
        if hold is not None:
            v *= 1 + sum(0.5 * (rets[a].iloc[t] if a != "TBILL" else rfd.iloc[t]) for a in hold)
        if nxt is not None:
            changed = 0.0 if hold is None else 0.5 * len(set(nxt) ^ set(hold)) / 2
            v *= 1 - COST * (1.0 if hold is None else 2 * changed)
            hold, nxt = nxt, None
        out.append(v if hold is not None else np.nan)
        if md[t] == k and r12.iloc[t].notna().sum() >= 5 and np.isfinite(tb12.iloc[t]):
            top = r12.iloc[t].dropna().sort_values(ascending=False).index[:2]
            nxt = [a if r12.iloc[t][a] > tb12.iloc[t] else "TBILL" for a in top]
    s = pd.Series(out, index=idx).dropna()
    return s.loc[start:]


# ---------------------------------------------------------------- grading

def boot(a, b):
    """Circular block bootstrap of paired monthly excess returns; one-sided H0: Sharpe(a) <= Sharpe(b)."""
    a, b = a.to_numpy(), b.to_numpy()
    n, rng = len(a), np.random.default_rng(SEED)
    sh = lambda x: x.mean() / x.std(ddof=1) * math.sqrt(12)  # noqa: E731
    d0, nb = sh(a) - sh(b), int(math.ceil(n / BLOCK))
    ds = np.empty(NBOOT)
    for j in range(NBOOT):
        idx = (rng.integers(0, n, nb)[:, None] + np.arange(BLOCK)[None, :]).ravel()[:n] % n
        ds[j] = sh(a[idx]) - sh(b[idx])
    return {"dsharpe": float(d0), "se": float(ds.std(ddof=1)), "p": float(np.mean(ds - d0 >= d0))}


def evaluate(curves, days, spmo, rf, ref=None):
    res = R5.judge(curves, spmo, rf, days)
    gap = {p: res["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in res["runs"]])) for p in ("full", "to_2025")}
    res["sharpe_gap"] = gap
    res["passes"] = res["passes"] and gap["full"] >= 0.05 and gap["to_2025"] >= 0.05
    k = int(np.argsort([r["full"]["Sharpe"] for r in res["runs"]])[len(curves) // 2])       # the median schedule
    c = curves[k]
    m = c.resample("ME").last().pct_change().dropna()
    sb = spmo.reindex(c.index).ffill().resample("ME").last().pct_change().reindex(m.index)
    rfm = rf.reindex(c.index).fillna(0).resample("ME").apply(lambda x: (1 + x).prod() - 1).reindex(m.index)
    b = boot(m - rfm, sb - rfm)
    corr = float(m.corr(sb))
    spmo_sh = float(np.median([r["bench_full"]["Sharpe"] for r in res["runs"]]))
    res["significance"] = {**b, "alpha": ALPHA, "beats_spmo": res["passes"] and b["p"] < ALPHA, "correlation": corr,
                           "adds_value_hurdle": spmo_sh * corr, "adds_value": res["median"]["full"]["Sharpe"] > spmo_sh * corr}
    if ref is not None:
        res["vs_round6_construction"] = {"median_sharpe": ref, "signal_gain": res["median"]["full"]["Sharpe"] - ref}
    return res


def cmd_run():
    S = R1.inputs()
    F = pd.read_pickle(R5.FUNDS)["funds"]
    E = pd.read_pickle(D / "round7_etfs.pkl")["etfs"]
    rf = risk_free_daily(F, F.index)
    OUT.mkdir(parents=True, exist_ok=True)
    P = R5.panels(S)
    R5.START1 = START                    # round 6's market caps on this round's start date as well
    P["size"], _ = R6.size_panel(S, P)
    spmo = F["SPMO"].dropna()
    months = [list(m) for m in R5.MONTHS]

    base = {m: run_stock(S, P, m, plain(P)) for m in R5.MONTHS}
    base_sh = float(np.median([R5.stats(c, rf)["Sharpe"] for c in base.values()]))
    res_fn, _ = residual_scores(S, P, F)
    q_fn, cov = quality_scores(S, P)
    e_fn, events = earnings_scores(S, P, F)
    curves = {"r7_residual": [run_stock(S, P, m, res_fn) for m in R5.MONTHS],
              "r7_quality": [run_stock(S, P, m, q_fn) for m in R5.MONTHS],
              "r7_earnings": [run_stock(S, P, m, e_fn) for m in R5.MONTHS],
              "r7_etf_rotation": [etf_rotation(E, rf, k) for k in R5.DAYS]}
    for name, cs in curves.items():
        pd.DataFrame({str(j): c for j, c in enumerate(cs)}).to_csv(OUT / f"{name}_schedules.csv")
    res = {n: evaluate(cs, ([[k] for k in R5.DAYS] if n == "r7_etf_rotation" else months), spmo, rf,
                       None if n == "r7_etf_rotation" else base_sh) for n, cs in curves.items()}
    spmo_w = spmo.loc[START:]
    trials = json.loads((RESULTS / "round6.json").read_text())["trials"]
    out = {"round": 7, "baseline": "SPMO", "baseline_label": "SPMO, the momentum fund", "inputs_end": "2026-09-29", "cut": R5.CUT,
           "labels": {"schedules": "Higher Sharpe than SPMO on", "walkforward": "Sharpe from Jul 2019"},
           "note": ("The four untested beat-SPMO candidates, judged against SPMO on 2016-07 to 2026-09. Passing also needs a median "
                    "Sharpe at least 0.05 above SPMO's; 'beats SPMO' needs a paired bootstrap p below 0.0125. The stock pickers "
                    "use round 6's construction, so their gain over it is the signal's own."),
           "trials": {**trials, "count": 297},
           "variants": {"SPMO": {"label": "SPMO, the momentum fund",
                                 "median": {"full": R5.stats(spmo_w, rf), "to_2025": R5.stats(spmo_w.loc[:R5.CUT], rf)},
                                 "walkforward": {"full": {"Sharpe": R5.stats(spmo.loc[R5.OOS:], rf)["Sharpe"]},
                                                 "to_2025": {"Sharpe": R5.stats(spmo.loc[R5.OOS:R5.CUT], rf)["Sharpe"]}}}},
           "round6_construction_median_sharpe": base_sh,
           "coverage": {"quality_gpa_median": float(np.median(cov)), "earnings_tickers": len(events)}}
    for k, v in res.items():
        out["variants"][k] = {"label": INFO[k][0], "description": INFO[k][1], **v}
    best = max(res, key=lambda k: res[k]["median"]["full"]["Sharpe"])
    out["findings"] = (f"SPMO over the window: Sharpe {out['variants']['SPMO']['median']['full']['Sharpe']:.2f}. Round 6's construction "
                       f"(plain risk-adjusted momentum) on the same window: median Sharpe {base_sh:.2f}. Best candidate: "
                       f"{INFO[best][0]} at {res[best]['median']['full']['Sharpe']:.2f}. Passed: "
                       f"{', '.join(INFO[k][0] for k in res if res[k]['passes']) or 'none'}.")
    (RESULTS / "round7.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round7.md").write_text(report(out))
    print(report(out))


def report(o):
    v = o["variants"]
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    s = v["SPMO"]["median"]
    lines = ["# Round 7: the four untested beat-SPMO candidates (2016-07 to 2026-09)", "", o["note"], "",
             f"SPMO: {pct(s['full']['CAGR'])} a year, Sharpe {s['full']['Sharpe']:.2f}, worst drawdown {pct(s['full']['Max drawdown'])}. "
             f"Round 6's construction on the same window: median Sharpe {o['round6_construction_median_sharpe']:.2f}.", "",
             "| Candidate | CAGR | Sharpe (gap to SPMO) | Worst drawdown | Higher Sharpe than SPMO | Sharpe from Jul 2019 | Through 2025 gap | Paired ΔSharpe ± SE, p | Corr | Adds value to SPMO | Passes |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k in INFO:
        x = v[k]
        t, sg, g = x["tests"], x["significance"], x["sharpe_gap"]
        lines.append(f"| {x['label']} | {pct(x['median']['full']['CAGR'])} | {x['median']['full']['Sharpe']:.2f} ({g['full']:+.2f}) | "
                     f"{pct(x['median']['full']['Max drawdown'])} {mark(t['full']['drawdown_pass'])} | {t['full']['sharpe_wins']}/{t['full']['n']} "
                     f"{mark(t['full']['schedules_pass'])} | {t['full']['walkforward_sharpe']:.2f} vs {t['full']['baseline_walkforward_sharpe']:.2f} "
                     f"{mark(t['full']['walkforward_pass'])} | {g['to_2025']:+.2f} | {sg['dsharpe']:+.2f} ± {sg['se']:.2f}, p {sg['p']:.3f} | "
                     f"{sg['correlation']:.2f} | {'yes' if sg['adds_value'] else 'no'} (hurdle {sg['adds_value_hurdle']:.2f}) | "
                     f"**{'yes' if x['passes'] else 'no'}**{' (beats SPMO)' if sg['beats_spmo'] else ''} |")
    lines += ["", "Signal value over round 6's construction (same window): " + "; ".join(
        f"{v[k]['label']} {v[k]['vs_round6_construction']['signal_gain']:+.2f} Sharpe" for k in INFO if "vs_round6_construction" in v[k]) + ".",
              f"Coverage: gross profitability known for a median {o['coverage']['quality_gpa_median']:.0%} of S&P 500 members; "
              f"earnings 8-K dates for {o['coverage']['earnings_tickers']} tickers.", "", o["findings"], "",
              f"Trials: {o['trials']['count']} after this round."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
