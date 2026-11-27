"""Phase 3: test the agent's actual rules (its own engine) under honest conditions, and variants.

Universes
  today : today's S&P 500+400 members back-filled to 2015 (what backtest.py uses)
  pit   : point-in-time S&P 500+400 members (research/pit_universe.py), incl. removed names Yahoo still has

Every variant changes ONE thing from the PIT baseline. Benchmarks are real, investable funds
(SPY, RSP equal-weight S&P 500, MTUM and SPMO momentum ETFs) plus equal-weight PIT members.

Usage: .venv/bin/python research/strategy_tests.py   -> research/results/strategy_tests.md (+ .pkl)
"""
import copy
import math
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import engine  # noqa: E402
from factor_tests import signals as factor_signals  # noqa: E402
from stats_utils import nw_tstat, ols, sharpe_stats  # noqa: E402

from data import load_universe  # noqa: E402
from mandate import load_mandate  # noqa: E402
from strategy import compute_features, load_params  # noqa: E402

D, OUT = HERE / "data", HERE / "results"
START, DEV_END = "2015-01-01", "2021-12-31"


# ------------------------------------------------------------------ setup

def setup():
    uni = load_universe()
    o = pd.read_pickle(D / "ohlcv.pkl")
    pit = pd.read_pickle(D / "pit_membership.pkl")
    px = pd.read_pickle(D / "pit_prices.pkl")
    etf = pd.read_pickle(D / "etfs.pkl")
    close = pd.concat([o["Close"], px["close"].reindex(o["Close"].index)], axis=1)
    volume = pd.concat([o["Volume"], px["volume"].reindex(o["Close"].index)], axis=1)
    opens = pd.concat([o["Open"], pd.DataFrame(index=o["Close"].index, columns=px["close"].columns, dtype=float)], axis=1)
    close = close.loc[:, ~close.columns.duplicated()]
    volume, opens = volume[close.columns], opens.reindex(columns=close.columns)
    sectors_today = uni.set_index("ticker")["sector"]
    sectors_all = pd.concat([sectors_today, px["sectors"][~px["sectors"].index.isin(sectors_today.index)]])
    sectors_all = sectors_all[sectors_all.index.isin(close.columns)]
    m500, m400 = pit["m500"], pit["m400"]

    def member_fn(d):
        k = m500.index.searchsorted(d, side="right") - 1
        return m500.iloc[k] | m400.iloc[k]
    rf = (etf["^IRX"].reindex(close.index).ffill() / 100 / 252).fillna(0)
    return dict(uni=uni, close=close, volume=volume, opens=opens, sectors_today=sectors_today,
                sectors_all=sectors_all, member_fn=member_fn, etf=etf, rf=rf, m500=m500, m400=m400)


# ------------------------------------------------------------------ metrics

def perf(eq, rf, spy, ew=None):
    eq = eq.dropna()
    r = eq.pct_change().dropna()
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    ex = r - rf.reindex(r.index).fillna(0)
    dd = (eq / eq.cummax() - 1).min()
    out = {"CAGR": (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1, "Vol": r.std() * math.sqrt(252),
           "Sharpe": ex.mean() / ex.std() * math.sqrt(252), "MaxDD": dd}
    out["Calmar"] = out["CAGR"] / abs(dd)
    me = eq.resample("ME").last().pct_change().dropna()
    ms = spy.reindex(eq.index).resample("ME").last().pct_change().reindex(me.index)
    mrf = rf.reindex(eq.index).resample("ME").sum().reindex(me.index)
    b, t, _ = ols((me - mrf).values, (ms - mrf).values)
    out.update({"Beta vs SPY": b[1], "Alpha vs SPY %/yr": b[0] * 1200, "t(alpha SPY)": t[0]})
    if ew is not None:
        mw = ew.reindex(eq.index).resample("ME").last().pct_change().reindex(me.index)
        b2, t2, _ = ols((me - mrf).values, (mw - mrf).values)
        out.update({"Alpha vs EW universe %/yr": b2[0] * 1200, "t(alpha EW)": t2[0]})
    return out


def ew_index(close, member_fn, start):
    """Monthly-rebalanced equal weight of point-in-time members with prices (and >= $5)."""
    c = close.loc[start:]
    r = c.pct_change(fill_method=None)
    me = c.index.to_series().groupby(c.index.to_period("M")).last()
    w = pd.DataFrame(0.0, index=c.index, columns=c.columns)
    prev = None
    for d in c.index:
        if prev is None or d.month != prev.month:
            mem = [t for t in member_fn(d) if t in c.columns]
            ok = c.loc[d, mem].dropna()
            ok = ok[ok >= 5].index
            cur = pd.Series(1 / len(ok), index=ok)
        w.loc[d, cur.index] = cur.values
        prev = d
    # weights set at close of day d apply to day d+1 returns; drift ignored within month (approximation)
    port = (w.shift(1) * r).sum(axis=1)
    return (1 + port).cumprod()


# ------------------------------------------------------------------ variant hooks

def vol_stop_fn(feat, k_init=1.5, k_trail=2.0, horizon_days=63, lo=0.12, hi=0.50):
    """Stops scaled to each stock's own volatility: k * sigma * sqrt(63/252), bounded."""
    vol = feat["vol"]

    def fn(p, t, i):
        s = vol[t].iloc[i]
        if pd.isna(s):
            return None
        scale = s * math.sqrt(horizon_days / 252)
        d_init = min(max(k_init * scale, lo), hi)
        d_trail = min(max(k_trail * scale, lo + 0.05), hi + 0.1)
        px = p["last_price"]
        if px <= p["avg_cost"] * (1 - d_init):
            return f"vol_stop: down {px / p['avg_cost'] - 1:.0%} (limit {d_init:.0%})"
        if px <= p["high"] * (1 - d_trail):
            return f"vol_trailing_stop: down {px / p['high'] - 1:.0%} (limit {d_trail:.0%})"
        return None
    return fn


def no_stop_fn(p, t, i):
    return None


def vol_target_fn(target=0.20, window=63, floor=0.30, ceil=0.95):
    def fn(i, eq_hist):
        if len(eq_hist) < window + 1:
            return None
        r = pd.Series(eq_hist[-(window + 1):]).pct_change().dropna()
        realized = r.std() * math.sqrt(252)
        return float(np.clip(target / realized, floor, ceil)) if realized > 0 else None
    return fn


# ------------------------------------------------------------------ main

def main():
    t0 = time.time()
    OUT.mkdir(exist_ok=True)
    S = setup()
    base_p, base_m = load_params("standard"), load_mandate("standard")
    close, volume, rf = S["close"], S["volume"], S["rf"]
    spy, etf = close["SPY"], S["etf"]

    feat_all = compute_features(close, volume, base_p)
    today_cols = [c for c in close.columns if c in S["sectors_today"].index or c in ("SPY", "QQQ")]
    feat_today = compute_features(close[today_cols], volume[today_cols], base_p)

    # signal panels for signal variants (swap into mom_long with weights 1/0)
    sig, _, _ = factor_signals(close, volume, spy)

    ew_pit = ew_index(close, S["member_fn"], START)
    ew_today = ew_index(close[today_cols], lambda d: set(S["sectors_today"].index), START)

    def P(**ch):
        p = copy.deepcopy(base_p)
        for path, v in ch.items():
            node = p
            *parents, leaf = path.split("__")
            for k in parents:
                node = node[k]
            node[leaf] = v
        return p

    def M(**ch):
        m = copy.deepcopy(base_m)
        for path, v in ch.items():
            node = m
            *parents, leaf = path.split("__")
            for k in parents:
                node = node[k]
            node[leaf] = v
        return m

    def feat_with(panel):
        f = dict(feat_all)
        f["mom_long"] = panel
        return f

    pit = dict(feat=feat_all, sectors=S["sectors_all"], member_fn=S["member_fn"])
    V = {
        "0. Agent as-is (today's universe, next-close fills)": dict(feat=feat_today, sectors=S["sectors_today"], member_fn=None),
        "1. PIT universe (baseline for everything below)": dict(**pit),
        "2. PIT + next-OPEN fills (how it trades live)": dict(**pit, fill="open"),
        "3. PIT + costs 50 bps/side": dict(**pit, mandate=M(costs__exchange_fee_bps=40, costs__assumed_slippage_bps=10)),
        "4. PIT + costs 5 bps/side (realistic Alpaca)": dict(**pit, mandate=M(costs__exchange_fee_bps=0, costs__assumed_slippage_bps=5)),
        "5. PIT, no stop-losses": dict(**pit, stop_fn=no_stop_fn),
        "6. PIT, volatility-scaled stops": dict(**pit, stop_fn="vol"),
        "7. PIT, wider fixed stops 30%/35%": dict(**pit, mandate=M(risk__position_stop_loss=0.30, risk__position_trailing_stop=0.35)),
        "8. PIT, no market regime filter": dict(**pit, params=P(regime__risk_off_invested=0.95)),
        "9. PIT, portfolio vol target 20%": dict(**pit, cap_fn=vol_target_fn(0.20)),
        "10. PIT, daily re-ranking": dict(**pit, rebalance_rule="daily"),
        "11. PIT, 30 positions": dict(**pit, params=P(selection__target_positions=30, selection__entry_rank_max=60,
                                                       selection__hold_rank_max=100),
                                      mandate=M(portfolio__positions={"min": 25, "max": 30})),
        "12. PIT, signal = pure 12-1": dict(**pit, params=P(signals__weights={"long_momentum": 1.0, "mid_momentum": 0.0, "low_volatility": 0.0})),
        "13. PIT, signal = risk-adjusted 12-1": dict(**pit, params=P(signals__risk_adjust_long=True,
                                                                   signals__weights={"long_momentum": 1.0, "mid_momentum": 0.0, "low_volatility": 0.0})),
        "14. PIT, signal = residual 12-1": dict(feat=feat_with(sig["Residual MOM 12-1"]), sectors=S["sectors_all"], member_fn=S["member_fn"],
                                              params=P(signals__weights={"long_momentum": 1.0, "mid_momentum": 0.0, "low_volatility": 0.0})),
        "15. PIT, no stops + vol target 20% + 30 positions": dict(**pit, stop_fn=no_stop_fn, cap_fn=vol_target_fn(0.20),
                                                                 params=P(selection__target_positions=30, selection__entry_rank_max=60,
                                                                          selection__hold_rank_max=100),
                                                                 mandate=M(portfolio__positions={"min": 25, "max": 30})),
    }

    results, curves, trades_all = {}, {}, {}
    for name, v in V.items():
        feat = v["feat"]
        stop = vol_stop_fn(feat) if v.get("stop_fn") == "vol" else v.get("stop_fn")
        curve, trades, state = engine.run(feat, v["sectors"], v.get("params", copy.deepcopy(base_p)),
                                          v.get("mandate", copy.deepcopy(base_m)), START,
                                          fill=v.get("fill", "close"), opens=S["opens"], stop_fn=stop,
                                          cap_fn=v.get("cap_fn"), member_fn=v["member_fn"],
                                          rebalance_rule=v.get("rebalance_rule", "monthly"))
        eq = curve["equity"]
        ew = ew_today if name.startswith("0.") else ew_pit
        res = perf(eq, rf, spy, ew)
        yrs = (eq.index[-1] - eq.index[0]).days / 365.25
        sells = trades[trades["action"].isin(["sell", "trim"])] if len(trades) else trades
        res["Turnover/yr"] = sells["value"].abs().sum() / eq.mean() / yrs if len(trades) else 0
        res["Avg invested"] = curve["invested"].mean()
        for lab, part in (("Dev CAGR", eq.loc[:DEV_END]), ("Holdout CAGR", eq.loc[DEV_END:])):
            res[lab] = (part.iloc[-1] / part.iloc[0]) ** (365.25 / (part.index[-1] - part.index[0]).days) - 1
        roll = (eq.pct_change(252) - spy.reindex(eq.index).pct_change(252)).dropna()
        res["12m windows beating SPY by 5+"] = (roll >= 0.05).mean()
        results[name], curves[name], trades_all[name] = res, eq, trades
        print(f"{time.time() - t0:6.0f}s  {name}: CAGR {res['CAGR']:.1%} Sharpe {res['Sharpe']:.2f} MaxDD {res['MaxDD']:.1%}",
              file=sys.stderr)

    # benchmarks over the same span
    span = curves["1. PIT universe (baseline for everything below)"].index
    bench = {"SPY": etf["SPY"], "RSP (equal-weight S&P 500)": etf["RSP"], "MTUM (momentum ETF)": etf["MTUM"],
             "QQQ": etf["QQQ"], "EW PIT members (monthly)": ew_pit, "EW today's members (monthly)": ew_today}
    for name, s in bench.items():
        s = s.reindex(span).ffill()
        res = perf(s, rf, spy)
        res["Dev CAGR"] = (s.loc[:DEV_END].iloc[-1] / s.iloc[0]) ** (365.25 / (pd.Timestamp(DEV_END) - s.index[0]).days) - 1
        h = s.loc[DEV_END:]
        res["Holdout CAGR"] = (h.iloc[-1] / h.iloc[0]) ** (365.25 / (h.index[-1] - h.index[0]).days) - 1
        results[f"[bench] {name}"], curves[f"[bench] {name}"] = res, s
    spmo = etf["SPMO"].reindex(span).ffill().loc["2015-10-12":]
    r_spmo = perf(spmo, rf, spy)
    r_spmo["Holdout CAGR"] = (spmo.loc[DEV_END:].iloc[-1] / spmo.loc[DEV_END:].iloc[0]) ** (
        365.25 / (spmo.index[-1] - spmo.loc[DEV_END:].index[0]).days) - 1
    results["[bench] SPMO (S&P 500 momentum ETF, from 2015-10)"], curves["[bench] SPMO"] = r_spmo, spmo

    df = pd.DataFrame(results).T
    pd.to_pickle({"results": df, "curves": curves, "trades": trades_all}, OUT / "strategy_tests.pkl")

    cols1 = ["CAGR", "Vol", "Sharpe", "MaxDD", "Calmar", "Dev CAGR", "Holdout CAGR"]
    cols2 = ["Beta vs SPY", "Alpha vs SPY %/yr", "t(alpha SPY)", "Alpha vs EW universe %/yr", "t(alpha EW)",
             "Turnover/yr", "Avg invested", "12m windows beating SPY by 5+"]
    fmt = lambda c, v: "" if pd.isna(v) else (f"{v:.2f}" if c in ("Sharpe", "Calmar", "Beta vs SPY", "t(alpha SPY)", "t(alpha EW)")
                                              else f"{v:.1f}" if "%/yr" in c else f"{v:.1%}")
    t1 = df[cols1].apply(lambda col: col.map(lambda v: fmt(col.name, v)))
    t2 = df[[c for c in cols2 if c in df]].apply(lambda col: col.map(lambda v: fmt(col.name, v)))

    # significance of the baseline and deflated Sharpe across all strategy variants tried
    strat = [k for k in curves if not k.startswith("[bench]")]
    srs = []
    for k in strat:
        r = curves[k].pct_change().dropna()
        ex = r - rf.reindex(r.index).fillna(0)
        srs.append(ex.mean() / ex.std() * math.sqrt(252))
    n_trials = len(strat) + 4 + 12   # + compare_variants.py (4) + walk-forward grid (12) already run
    var_sr = float(np.var(srs, ddof=1))
    lines_sig = []
    for k in ("0. Agent as-is (today's universe, next-close fills)", "1. PIT universe (baseline for everything below)",
              "2. PIT + next-OPEN fills (how it trades live)"):
        r = curves[k].pct_change().dropna()
        ex = r - rf.reindex(r.index).fillna(0)
        st = sharpe_stats(ex, n_trials=n_trials, var_trials_sr=var_sr)
        # active return vs EW members and vs SPY: is the edge itself significant?
        ew = ew_today if k.startswith("0.") else ew_pit
        act = r - ew.reindex(r.index).pct_change().fillna(0)
        act_spy = r - spy.reindex(r.index).pct_change().fillna(0)
        st_a = sharpe_stats(act)
        st_s = sharpe_stats(act_spy)
        lines_sig.append(f"| {k} | {st['SR_ann']:.2f} ± {st['SE_ann']:.2f} | {st['t']:.2f} | {st['DSR']:.2f} | "
                         f"{st_s['SR_ann']:.2f} (t={st_s['t']:.2f}) | {st_a['SR_ann']:.2f} (t={st_a['t']:.2f}) |")

    lines = ["# Phase 3: strategy tests on the agent's own engine", "",
             f"Span {span[0].date()} to {span[-1].date()}. Dev = through {DEV_END}; holdout = 2022 on. "
             "Sharpe uses excess returns over 13-week T-bills (^IRX). Alphas: monthly regressions, Newey-West t. "
             "Each numbered variant changes one thing from variant 1 (except 15).", "",
             "## Returns and risk", t1.to_markdown(), "", "## Alpha, turnover, mandate checks", t2.to_markdown(), "",
             "## Statistical significance",
             f"Deflated Sharpe uses {n_trials} trials (this study's {len(strat)} variants + 16 earlier ones in "
             f"compare_variants.py/walkforward.py) with cross-trial Sharpe variance {var_sr:.3f}.", "",
             "| run | Sharpe ± SE | t | Deflated Sharpe prob. | Info. ratio vs SPY | Info. ratio vs EW members |",
             "|---|---|---|---|---|---|", *lines_sig, ""]

    # exits analysis for the PIT baseline: what happened after stop-outs?
    tr = trades_all["1. PIT universe (baseline for everything below)"]
    exits = tr[tr["action"] == "sell"].copy()
    exits["kind"] = exits["reason"].str.split(":").str[0]
    post = []
    for _, e in exits.iterrows():
        t, d = e["ticker"], e["date"]
        i = close.index.get_loc(d)
        j = min(i + 63, len(close) - 1)
        if j - i < 20:
            continue
        stock = close[t].iloc[j] / close[t].iloc[i] - 1
        mkt = ew_pit.iloc[ew_pit.index.get_loc(close.index[j])] / ew_pit.iloc[ew_pit.index.get_loc(d)] - 1 \
            if d in ew_pit.index else np.nan
        post.append({"kind": e["kind"], "excess_3m": stock - mkt, "pnl": e["realized_pnl"]})
    post = pd.DataFrame(post)
    g = post.groupby("kind").agg(n=("excess_3m", "size"), next_3m_excess=("excess_3m", "mean"),
                                 t=("excess_3m", lambda x: nw_tstat(x, 0)), realized_pnl=("pnl", "sum"))
    lines += ["## What happened to stocks after the agent sold them (PIT baseline)",
              "Next-63-trading-day return of the sold stock minus the equal-weight universe. Positive = the stock kept "
              "outperforming after it was sold (the exit cost money).", "",
              g.to_markdown(floatfmt=".3f"), ""]
    text = "\n".join(lines)
    (OUT / "strategy_tests.md").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
