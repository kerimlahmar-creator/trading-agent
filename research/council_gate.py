"""Council gate (2026-10-01): is vol-targeting worth testing on SPMO? (journey/journey.yaml, "Pre-registered: vol-targeted SPMO").

Stage 0 of council/beat-spmo/RECOMMENDATION.md, option A. Out-of-window data only (nothing after 2015-10-09).

Rule (frozen): exposure = min(1, 0.18 / 63-day realized volatility of daily returns, annualized x sqrt(252)), set from
volatility at each month-end close and held through the next month; the rest earns the risk-free rate. No leverage,
no band, no costs.

  Series 1: Ken French value-weighted top prior-return decile ("Hi PRIOR", daily file, portfolios formed daily on
            returns from day -250 to -21), 1927-07 to 2015-09, RF from the Fama-French daily factors file.
  Series 2: SPY 2002-10 to 2015-09 (first month with 63 days of history), ^IRX/100/252 as the daily risk-free rate.

Statistic: Sharpe of monthly excess returns x sqrt(12), rule minus buy-and-hold (dSR).
Gate passes only if all three hold:
  1. one-sided circular block bootstrap p < 0.01 on series 1 (12-month blocks, 10,000 resamples, seed 0). Primary
     p is the shifted-null test: share of resamples with dSR* - dSR >= dSR. The percentile share (dSR* <= 0) is
     reported for information.
  2. dSR >= +0.10 in each half of series 1 (1927-07..1969-12 and 1970-01..2015-09).
  3. dSR >= -0.05 on series 2.
Reported, not graded: CAGR, volatility, average exposure, worst drawdown and 2007-09 drawdown for the rule, buy-and-hold,
and a fixed allocation at the rule's average exposure.

  .venv/bin/python research/council_gate.py run    writes research/data/french/gate_inputs.pkl (frozen inputs) and
                                                   backtest_results/council_gate.{json,md}
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FR = HERE / "data" / "french"
DECILE_CSV = FR / "10_Portfolios_Prior_12_2_Daily.csv"
FACTORS_CSV = FR / "F-F_Research_Data_Factors_daily.csv"
FUNDS = HERE / "data" / "round5_funds.pkl"
FROZEN = FR / "gate_inputs.pkl"
OUT = ROOT / "backtest_results"

TARGET, LOOKBACK = 0.18, 63
S1 = ("1927-07", "2015-09")
HALVES = [("1927-07", "1969-12"), ("1970-01", "2015-09")]
S2 = ("2002-10", "2015-09")
CRISIS = ("2007-01", "2009-12")
BLOCK, NBOOT, SEED, ALPHA = 12, 10_000, 0, 0.01


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read_section(path, header_contains):
    """Read one daily section of a Ken French CSV: from the line after `header_contains` to the next blank line."""
    lines = Path(path).read_text().splitlines()
    start = next(i for i, l in enumerate(lines) if header_contains in l)
    if "," not in lines[start]:                                # a title line; the column header follows it
        start += 1
    rows = []
    for l in lines[start + 1:]:
        if not l.strip() or not l.strip()[0].isdigit():
            break
        rows.append(l)
    cols = [c.strip() for c in lines[start].split(",")]
    df = pd.DataFrame([[x.strip() for x in r.split(",")] for r in rows], columns=["date"] + cols[1:])
    df.index = pd.to_datetime(df.pop("date"), format="%Y%m%d")
    df = df.astype(float)
    if (df <= -99.99).any().any():
        raise SystemExit(f"missing values in {path.name}")
    return df / 100


def freeze():
    dec = read_section(DECILE_CSV, "Average Value Weighted Returns -- Daily")["Hi PRIOR"].rename("mom_hi")
    ff = read_section(FACTORS_CSV, "Mkt-RF")
    rf = ff["RF"].rename("rf")
    funds = pd.read_pickle(FUNDS)["funds"]
    spy = funds["SPY"].dropna()
    spy = spy[spy.index <= "2015-10-09"]
    irx = funds["^IRX"].reindex(spy.index).ffill()
    vintage = Path(DECILE_CSV).read_text().splitlines()[0].strip()
    obj = {"mom_hi": dec, "rf": rf, "spy": spy, "spy_rf": (irx / 100 / 252).rename("rf"),
           "note": f"{vintage} Files: {DECILE_CSV.name} sha256 {sha(DECILE_CSV)}; {FACTORS_CSV.name} sha256 "
                   f"{sha(FACTORS_CSV)}. SPY and ^IRX from round5_funds.pkl, cut at 2015-10-09."}
    pd.to_pickle(obj, FROZEN)
    return obj


def monthly(daily_ret, daily_rf):
    """Monthly decile return, monthly rf, and month-end exposure applied to the NEXT month."""
    vol = daily_ret.rolling(LOOKBACK).std() * np.sqrt(252)
    me = daily_ret.groupby(daily_ret.index.to_period("M"))
    R = me.apply(lambda x: (1 + x).prod() - 1)
    RF = daily_rf.reindex(daily_ret.index).fillna(0).groupby(daily_ret.index.to_period("M")).apply(lambda x: (1 + x).prod() - 1)
    vol_me = vol.groupby(vol.index.to_period("M")).last()
    expo = np.minimum(1.0, TARGET / vol_me).shift(1)          # set at month-end m, earned in month m+1
    return pd.DataFrame({"R": R, "RF": RF, "e": expo}).dropna()


def sharpe(x):
    return float(x.mean() / x.std(ddof=1) * np.sqrt(12))


def series(df, lo, hi):
    d = df.loc[pd.Period(lo, "M"):pd.Period(hi, "M")]
    bh = d["R"] - d["RF"]
    rule = d["e"] * (d["R"] - d["RF"])
    fixed = d["e"].mean() * (d["R"] - d["RF"])
    return d, bh, rule, fixed


def curve(ex, rf):
    return (1 + ex + rf).cumprod()


def stats(ex, rf, crisis=None):
    eq = curve(ex, rf)
    yrs = len(ex) / 12
    dd = eq / eq.cummax() - 1
    out = {"cagr": float(eq.iloc[-1] ** (1 / yrs) - 1), "vol": float((ex + rf).std(ddof=1) * np.sqrt(12)),
           "sharpe": sharpe(ex), "max_dd": float(dd.min())}
    if crisis is not None:
        c = eq.loc[pd.Period(crisis[0], "M"):pd.Period(crisis[1], "M")]
        out["dd_2007_09"] = float((c / c.cummax() - 1).min())
    return out


def boot(rule, bh):
    """Circular block bootstrap of the paired monthly series; one-sided H0: dSR <= 0."""
    a, b = rule.to_numpy(), bh.to_numpy()
    n = len(a)
    rng = np.random.default_rng(SEED)
    d0 = sharpe(rule) - sharpe(bh)
    nb = int(np.ceil(n / BLOCK))
    ds = np.empty(NBOOT)
    for k in range(NBOOT):
        starts = rng.integers(0, n, nb)
        idx = (starts[:, None] + np.arange(BLOCK)[None, :]).ravel()[:n] % n
        x, y = a[idx], b[idx]
        ds[k] = (x.mean() / x.std(ddof=1) - y.mean() / y.std(ddof=1)) * np.sqrt(12)
    return {"dsr": d0, "p_shifted": float(np.mean(ds - d0 >= d0)), "p_percentile": float(np.mean(ds <= 0)),
            "boot_se": float(ds.std(ddof=1))}


def run():
    S = freeze()
    m1 = monthly(S["mom_hi"], S["rf"])
    d1, bh1, rule1, fix1 = series(m1, *S1)
    test1 = boot(rule1, bh1)
    halves = []
    for lo, hi in HALVES:
        _, bh, rule, _ = series(m1, lo, hi)
        halves.append({"from": lo, "to": hi, "bh": sharpe(bh), "rule": sharpe(rule), "dsr": sharpe(rule) - sharpe(bh)})
    spy_ret = S["spy"].pct_change().dropna()
    m2 = monthly(spy_ret, S["spy_rf"])
    d2, bh2, rule2, fix2 = series(m2, *S2)
    spy_dsr = sharpe(rule2) - sharpe(bh2)

    c1 = test1["p_shifted"] < ALPHA
    c2 = all(h["dsr"] >= 0.10 for h in halves)
    c3 = spy_dsr >= -0.05
    o = {
        "rule": f"exposure = min(1, {TARGET} / {LOOKBACK}-day vol), set at month-end, rest at the risk-free rate",
        "inputs": S["note"],
        "momentum": {"window": list(S1), "months": len(d1), "avg_exposure": float(d1["e"].mean()),
                     "share_below_1": float((d1["e"] < 1).mean()),
                     "buy_hold": stats(bh1, d1["RF"]), "rule": stats(rule1, d1["RF"]),
                     "fixed_at_avg_exposure": stats(fix1, d1["RF"]), "test": test1, "halves": halves},
        "spy": {"window": list(S2), "months": len(d2), "avg_exposure": float(d2["e"].mean()),
                "share_below_1": float((d2["e"] < 1).mean()),
                "buy_hold": stats(bh2, d2["RF"], CRISIS), "rule": stats(rule2, d2["RF"], CRISIS),
                "fixed_at_avg_exposure": stats(fix2, d2["RF"], CRISIS), "dsr": spy_dsr},
        "conditions": {"1_bootstrap_p_below_0.01": c1, "2_both_halves_at_least_+0.10": c2,
                       "3_spy_no_worse_than_-0.05": c3},
        "passes": bool(c1 and c2 and c3),
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "council_gate.json").write_text(json.dumps(o, indent=2))
    (OUT / "council_gate.md").write_text(report(o))
    print(report(o))


def pct(x):
    return f"{x * 100:.1f}%"


def report(o):
    m, s = o["momentum"], o["spy"]
    yn = lambda b: "✓" if b else "✗"
    L = ["# Council gate: does capping exposure by volatility help, on data before SPMO existed?", "",
         f"Rule: {o['rule']}. Pre-registered in journey/journey.yaml before this run. Inputs: {o['inputs']}", "",
         "## The three conditions", "",
         "| Condition | Result | Passes |", "|---|---|---|",
         f"| 1. Momentum decile 1927-07 to 2015-09: one-sided bootstrap p < 0.01 | Sharpe gain {m['test']['dsr']:+.3f}, "
         f"p = {m['test']['p_shifted']:.4f} (percentile share {m['test']['p_percentile']:.4f}; bootstrap SE "
         f"{m['test']['boot_se']:.3f}) | {yn(o['conditions']['1_bootstrap_p_below_0.01'])} |",
         f"| 2. Gain at least +0.10 in each half | " + "; ".join(
             f"{h['from'][:4]}-{h['to'][:4]}: {h['bh']:.2f} -> {h['rule']:.2f} ({h['dsr']:+.3f})" for h in m["halves"])
         + f" | {yn(o['conditions']['2_both_halves_at_least_+0.10'])} |",
         f"| 3. SPY 2002-10 to 2015-09: gain no worse than -0.05 | {s['buy_hold']['sharpe']:.2f} -> {s['rule']['sharpe']:.2f} "
         f"({s['dsr']:+.3f}) | {yn(o['conditions']['3_spy_no_worse_than_-0.05'])} |", "",
         f"**Gate: {'PASSES, stage 1 (SPMO, 2016-2026) may run' if o['passes'] else 'FAILS, stage 1 does not run; the beat-SPMO line ends'}.**",
         "", "## Detail (reported, not graded)", "",
         "| Series | Version | CAGR | Volatility | Sharpe | Worst drawdown | 2007-09 drawdown |", "|---|---|---|---|---|---|---|"]
    for name, x in (("Momentum decile", m), ("SPY", s)):
        for k, lab in (("buy_hold", "buy and hold"), ("rule", "vol-capped rule"),
                       ("fixed_at_avg_exposure", f"fixed at {pct(x['avg_exposure'])}")):
            v = x[k]
            L.append(f"| {name} | {lab} | {pct(v['cagr'])} | {pct(v['vol'])} | {v['sharpe']:.2f} | {pct(v['max_dd'])} | "
                     f"{pct(v['dd_2007_09']) if 'dd_2007_09' in v else '–'} |")
    L += ["", f"Momentum: {m['months']} months, average exposure {pct(m['avg_exposure'])}, below 100% in "
          f"{pct(m['share_below_1'])} of months. SPY: {s['months']} months, average exposure {pct(s['avg_exposure'])}, "
          f"below 100% in {pct(s['share_below_1'])} of months.", "",
          "The French daily decile is re-formed every day on returns from day -250 to -21, so it is a long-only momentum "
          "portfolio with much higher turnover than SPMO; no costs are charged in this gate.", "",
          "Trials: 293 after this run."]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    if sys.argv[1:] != ["run"]:
        raise SystemExit(__doc__)
    run()
