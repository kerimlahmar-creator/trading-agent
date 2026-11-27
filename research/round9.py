"""Round 9 (2026-10-01): industry momentum (journey/journey.yaml, "Round 9 pre-registered").

Rule: rank industries by total return over the last 12 months, hold the top 3 equally, 0.15% per side on changes.
  Gate (monthly, 1927-07..2015-09): Ken French 12 value-weighted industries vs the market; Sharpe >= market + 0.10 in
  each half (1927-69, 1970-2015) and paired block-bootstrap p < 0.01. Info: 49 industries (top 10), top momentum decile.
  Window (2015-10..2026-09): sector SPDRs, decision on trading day k = 1..5, vs SPMO: median Sharpe >= SPMO + 0.05,
  higher on >= 4 of 5 schedules, median worst drawdown no deeper, all again through 2025.

  .venv/bin/python research/round9.py run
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
from data import risk_free_daily  # noqa: E402
from strategy import month_day  # noqa: E402

D, FR, RESULTS = HERE / "data", HERE / "data" / "french", R1.RESULTS
COST, BLOCK, NBOOT, SEED = 0.0015, 6, 5000, 9
GATE = ("1927-07", "2015-09")
HALVES = [("1927-07", "1969-12"), ("1970-01", "2015-09")]
SECTORS = ["XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU", "XLRE", "XLC"]


def read_monthly(path, header_contains):
    lines = Path(path).read_text().splitlines()
    start = next(i for i, l in enumerate(lines) if header_contains in l)
    if "," not in lines[start]:
        start += 1
    rows = []
    for l in lines[start + 1:]:
        s = l.strip()
        if not s or not s[0].isdigit() or len(s.split(",")[0].strip()) != 6:
            break
        rows.append(l)
    cols = [c.strip() for c in lines[start].split(",")]
    df = pd.DataFrame([[x.strip() for x in r.split(",")] for r in rows], columns=["date"] + cols[1:])
    df.index = pd.PeriodIndex(pd.to_datetime(df.pop("date"), format="%Y%m"), freq="M")
    df = df.astype(float)
    return df.where(df > -99.99) / 100


def rotation(R, n):
    """Monthly returns of holding the top n by trailing 12-month return (months m-12..m-1), net of costs."""
    cum = (1 + R).rolling(12, min_periods=12).apply(np.prod, raw=True) - 1
    out, prev = {}, pd.Series(0.0, index=R.columns)
    for k in range(12, len(R)):
        sig = cum.iloc[k - 1].dropna()
        avail = R.iloc[k].dropna().index
        sig = sig[sig.index.isin(avail)]
        if len(sig) < n:
            continue
        top = sig.sort_values(ascending=False).index[:n]
        w = pd.Series(0.0, index=R.columns)
        w[top] = 1.0 / n
        cost = COST * float((w - prev).abs().sum())
        out[R.index[k]] = float((R.iloc[k][top]).mean()) - cost
        prev = w
    return pd.Series(out)


def sharpe(x):
    return float(x.mean() / x.std(ddof=1) * math.sqrt(12))


def boot(a, b):
    a, b = a.to_numpy(), b.to_numpy()
    n, rng = len(a), np.random.default_rng(SEED)
    d0, nb = sharpe(pd.Series(a)) - sharpe(pd.Series(b)), int(math.ceil(n / BLOCK))
    ds = np.empty(NBOOT)
    for j in range(NBOOT):
        idx = (rng.integers(0, n, nb)[:, None] + np.arange(BLOCK)[None, :]).ravel()[:n] % n
        x, y = a[idx], b[idx]
        ds[j] = (x.mean() / x.std(ddof=1) - y.mean() / y.std(ddof=1)) * math.sqrt(12)
    return {"dsharpe": d0, "se": float(ds.std(ddof=1)), "p": float(np.mean(ds - d0 >= d0))}


def mstats(r, rf):
    eq = (1 + r).cumprod()
    return {"CAGR": float(eq.iloc[-1] ** (12 / len(r)) - 1), "Sharpe": sharpe(r - rf.reindex(r.index)),
            "Max drawdown": float((eq / eq.cummax() - 1).min()), "Volatility": float(r.std(ddof=1) * math.sqrt(12))}


def gate():
    ind12 = read_monthly(FR / "12_Industry_Portfolios.csv", "Average Value Weighted Returns -- Monthly")
    ind49 = read_monthly(FR / "49_Industry_Portfolios.csv", "Average Value Weighted Returns -- Monthly")
    ff = read_monthly(FR / "F-F_Research_Data_Factors.csv", "Mkt-RF")
    dec = read_monthly(FR / "10_Portfolios_Prior_12_2.csv", "Value Weight Returns -- Monthly")["Hi PRIOR"]
    mkt, rf = ff["Mkt-RF"] + ff["RF"], ff["RF"]
    s12, s49 = rotation(ind12, 3), rotation(ind49, 10)
    a, z = pd.Period(GATE[0], "M"), pd.Period(GATE[1], "M")
    sl = lambda x, lo=a, hi=z: x.loc[lo:hi]  # noqa: E731
    res = {"full": {n: mstats(sl(x), rf) for n, x in (("industry12", s12), ("industry49", s49), ("market", mkt), ("mom_decile", dec))}}
    halves = []
    for lo, hi in HALVES:
        lo, hi = pd.Period(lo, "M"), pd.Period(hi, "M")
        h = {n: mstats(sl(x, lo, hi), rf) for n, x in (("industry12", s12), ("industry49", s49), ("market", mkt))}
        h["gain"] = h["industry12"]["Sharpe"] - h["market"]["Sharpe"]
        halves.append({"span": [str(lo), str(hi)], **h})
    ex12, exm = (sl(s12) - rf.reindex(sl(s12).index)), (sl(mkt) - rf.reindex(sl(mkt).index))
    b = boot(ex12, exm.reindex(ex12.index))
    checks = {"half1_gain>=0.10": halves[0]["gain"] >= 0.10, "half2_gain>=0.10": halves[1]["gain"] >= 0.10, "p<0.01": b["p"] < 0.01}
    return {"full": res["full"], "halves": halves, "bootstrap": b, "checks": checks, "passes": all(checks.values()),
            "recent": {n: mstats(x.loc[pd.Period("2015-10", "M"):], rf) for n, x in (("industry12", s12), ("market", mkt))}}


def sector_rotation(E, k, n=3):
    px = E[SECTORS]
    idx = px.index
    r = px.pct_change()
    r12 = px / px.shift(252) - 1
    md = month_day(idx)
    hold, nxt, v, out = None, None, 100_000.0, []
    for t in range(len(idx)):
        if hold is not None:
            v *= 1 + float(np.mean([r[a].iloc[t] for a in hold]))
        if nxt is not None:
            changed = n if hold is None else len(set(nxt) - set(hold))
            v *= 1 - (COST if hold is None else 2 * COST) * changed / n
            hold, nxt = nxt, None
        out.append(v if hold is not None else np.nan)
        if md[t] == k and r12.iloc[t].notna().sum() >= n:
            nxt = list(r12.iloc[t].dropna().sort_values(ascending=False).index[:n])
    return pd.Series(out, index=idx).dropna()


def window():
    E = pd.read_pickle(D / "round9_sectors.pkl")["etfs"]
    F = pd.read_pickle(R5.FUNDS)["funds"]
    rf = risk_free_daily(F, F.index)
    spmo = F["SPMO"].dropna()
    curves = [sector_rotation(E, k).loc["2015-10-12":] for k in R5.DAYS]
    curves = [c / c.iloc[0] * 100_000 for c in curves]
    res = R5.judge(curves, spmo, rf, [[k] for k in R5.DAYS])
    spy = E["SPY"].dropna()
    gap = {p: res["median"][p]["Sharpe"] - float(np.median([r["bench_" + p]["Sharpe"] for r in res["runs"]])) for p in ("full", "to_2025")}
    checks = {f"{p}_{c}": ok for p in ("full", "to_2025") for c, ok in
              (("sharpe_gap>=0.05", gap[p] >= 0.05), ("wins>=4", res["tests"][p]["sharpe_wins"] >= 4), ("dd_no_deeper", res["tests"][p]["drawdown_pass"]))}
    return {"median": res["median"], "gap": gap, "tests": res["tests"], "checks": checks, "passes": all(checks.values()),
            "spmo": R5.stats(spmo.loc["2015-10-12":], rf), "spy": R5.stats(spy.loc["2015-10-12":], rf)}


def cmd_run():
    g, w = gate(), window()
    out = {"round": 9, "gate": g, "window": w, "passes": g["passes"] and w["passes"]}
    (RESULTS / "round9.json").write_text(json.dumps(R1.clean(out), indent=1))
    (RESULTS / "round9.md").write_text(report(out))
    print(report(out))


def report(o):
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    mark = lambda ok: "✓" if ok else "✗"  # noqa: E731
    g, w = o["gate"], o["window"]
    lines = ["# Round 9: industry momentum (top 3 industries by 12-month return)", "",
             f"## Gate, 1927-07 to 2015-09 (monthly, Ken French): {'PASSES' if g['passes'] else 'fails'}", "",
             "| Portfolio | CAGR | Sharpe | Volatility | Worst drawdown |", "|---|---|---|---|---|"]
    for n, lab in (("industry12", "Top 3 of 12 industries"), ("industry49", "Top 10 of 49 industries (info)"),
                   ("market", "US market"), ("mom_decile", "Top stock-momentum decile (info)")):
        x = g["full"][n]
        lines.append(f"| {lab} | {pct(x['CAGR'])} | {x['Sharpe']:.2f} | {pct(x['Volatility'])} | {pct(x['Max drawdown'])} |")
    lines += [""] + [f"- {h['span'][0]} to {h['span'][1]}: 12 industries Sharpe {h['industry12']['Sharpe']:.2f}, 49 industries "
                     f"{h['industry49']['Sharpe']:.2f}, market {h['market']['Sharpe']:.2f} (gain {h['gain']:+.2f})" for h in g["halves"]]
    b = g["bootstrap"]
    lines += [f"- Paired Sharpe gain over the market, full span: {b['dsharpe']:+.2f} ± {b['se']:.2f}, p = {b['p']:.4f}",
              "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in g["checks"].items()),
              f"- Same rule after 2015 (French data): 12 industries Sharpe {g['recent']['industry12']['Sharpe']:.2f} vs market "
              f"{g['recent']['market']['Sharpe']:.2f}", "",
              f"## Window, 2015-10 to 2026-09 (sector SPDRs vs SPMO): {'PASSES' if w['passes'] else 'fails'}", "",
              "| Portfolio | CAGR | Sharpe | Worst drawdown |", "|---|---|---|---|",
              f"| Sector rotation (median of 5 schedules) | {pct(w['median']['full']['CAGR'])} | {w['median']['full']['Sharpe']:.2f} | {pct(w['median']['full']['Max drawdown'])} |",
              f"| SPMO | {pct(w['spmo']['CAGR'])} | {w['spmo']['Sharpe']:.2f} | {pct(w['spmo']['Max drawdown'])} |",
              f"| SPY | {pct(w['spy']['CAGR'])} | {w['spy']['Sharpe']:.2f} | {pct(w['spy']['Max drawdown'])} |", "",
              f"- Sharpe gap to SPMO: {w['gap']['full']:+.2f} (through 2025 {w['gap']['to_2025']:+.2f}); higher than SPMO on "
              f"{w['tests']['full']['sharpe_wins']} of 5 schedules", "- Checks: " + "; ".join(f"{k} {mark(v)}" for k, v in w["checks"].items()), "",
              f"**Overall: {'passes' if o['passes'] else 'does not pass'}** (needs the gate and the window)."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    {"run": cmd_run}[sys.argv[1]]()
