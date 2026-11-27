"""Backtest the strategy with the same rules the paper trader uses.

Signals use day t's close; orders fill at day t+1's close with slippage.
Rebalance on the first trading day of each month (or, for a mode with tranches, each tranche on its own
trading day of the month); stops and the drawdown ladder are checked daily.

Universe (default "pit"): the stocks that were really in the S&P 500 or S&P 400 on each date,
including names that have since been removed (where Yahoo still has prices). The old default,
"today", back-fills TODAY's members and roughly doubled the CAGR through look-ahead bias
(research/REPORT.md). A little survivorship bias remains: removed companies that were acquired
or went bankrupt usually have no Yahoo prices.

Graded against SPY and the real momentum ETFs SPMO and MTUM with Sharpe standard errors, the
deflated Sharpe ratio and information ratios (evaluation.py).

Risk mode: --mode standard|riskx2 (risk_modes.yaml); default = the live agent's active mode.

Usage: python backtest.py [--start 2015-01-01] [--end 2026-09-30] [--universe pit|today] [--mode riskx2] [--out summary]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from data import load_backtest_data, load_benchmarks, load_prices, load_universe, pit_eligible, risk_free_daily
from evaluation import grade, grade_lines, performance
from mandate import load_mandate
from strategy import book_step, compute_features, load_params, merge_book, month_day, new_book, schedule

OUT_DIR = Path(__file__).with_name("backtest_results")
BENCH_COLUMNS = ["SPY", "QQQ", "RSP", "MTUM", "SPMO"]
BENCH_LABELS = {"RSP": "RSP (equal-wt S&P 500)", "MTUM": "MTUM (momentum ETF)", "SPMO": "SPMO (momentum ETF)"}


def run(start="2015-01-01", end=None, params=None, mandate=None, universe="pit", mode=None, day_shift=0):
    """day_shift moves every tranche's rebalance day later by that many trading days (timing-luck tests).
    Returns (curve, trades, state, close); for a book of tranches `state` is the merged view."""
    mandate, params = mandate or load_mandate(mode), params or load_params(mode)
    if universe == "pit":
        close, volume, sectors, membership = load_backtest_data()
        eligible = pit_eligible(membership, mandate)
    elif universe == "today":
        uni = load_universe()
        sectors = uni.set_index("ticker")["sector"]
        close, volume = load_prices(uni["ticker"])
        eligible = None
    else:
        raise ValueError(f"universe must be 'pit' or 'today', not {universe!r}")
    if end:
        close, volume = close.loc[:end], volume.loc[:end]
    feat = compute_features(close, volume, params)
    curve, trades, book = simulate_book(feat, sectors, eligible, params, mandate, start, day_shift)
    return curve, trades, merge_book(book), close


def simulate_book(feat, sectors, eligible, params, mandate, start, day_shift=0):
    """The day-by-day loop on precomputed features. eligible(date) -> tickers allowed that day, or None."""
    dates = feat["close"].index
    days, mday = schedule(mandate, day_shift), month_day(dates)
    book = new_book(mandate["account"]["paper_capital_usd"], mandate)
    pending, log, rows = [[] for _ in book], [], []
    i0 = dates.searchsorted(pd.Timestamp(start))
    for i in range(i0, len(dates)):
        d = dates[i]
        # the original single portfolio built its first positions on the start day, whatever the date
        pending, ctx = book_step(book, pending, feat, i, sectors, params, mandate, days, mday, log,
                                 universe=eligible(d) if eligible else None,
                                 force_first=(i == i0 and len(book) == 1 and day_shift == 0))
        rows.append({"date": d, "equity": ctx["equity"], "invested": ctx["invested"],
                     "positions": ctx["positions"], "risk_on": ctx["risk_on"], "halted": ctx["halted"]})
    return pd.DataFrame(rows).set_index("date"), pd.DataFrame(log), book


def stats(equity, rf_daily=None):
    """Performance of an equity curve. Sharpe is on excess returns over T-bills when rf_daily is given."""
    rf = rf_daily if rf_daily is not None else pd.Series(0.0, index=equity.index)
    out = performance(equity, rf)
    out["Worst day"] = equity.pct_change().min()
    return out


def report(curve, trades, state, close, universe="pit", mode_label=None, mode_name=None):
    eq = curve["equity"]
    bench_all = load_benchmarks()
    rf = risk_free_daily(bench_all, eq.index)
    bench = {b: bench_all[b].reindex(eq.index).ffill() for b in BENCH_COLUMNS if b in bench_all}
    cols = {"Strategy": stats(eq, rf)}
    for b, s in bench.items():
        s = s.dropna()
        if len(s) > 20:
            cols[BENCH_LABELS.get(b, b) + ("*" if s.index[0] > eq.index[0] + pd.Timedelta(days=7) else "")] = stats(s, rf)
    table = pd.DataFrame(cols)

    def yearly(s):
        s = s.dropna()
        y = s.resample("YE").last().pct_change()
        y.iloc[0] = s.loc[:f"{s.index[0].year}"].iloc[-1] / s.iloc[0] - 1
        y.index = y.index.year
        return y
    years = pd.DataFrame({"Strategy": yearly(eq), **{b: yearly(s) for b, s in bench.items()}})
    years["vs SPY"] = years["Strategy"] - years["SPY"]
    if "SPMO" in years:
        years["vs SPMO"] = years["Strategy"] - years["SPMO"]

    g = grade(eq, bench_all, rf)
    roll = (eq.pct_change(252) - bench["SPY"].pct_change(252)).dropna()
    roll_spmo = (eq.pct_change(252) - bench["SPMO"].pct_change(252)).dropna() if "SPMO" in bench else None
    mandate_dd = load_mandate(mode_name)["risk"]["max_drawdown_hard"] if mode_name else load_mandate()["risk"]["max_drawdown_hard"]
    n_years = (eq.index[-1] - eq.index[0]).days / 365.25
    sells = trades[trades["action"].isin(["sell", "trim"])]
    closed = trades[trades["action"] == "sell"]
    reasons = closed["reason"].str.split(":").str[0].value_counts()
    buys = trades[trades["action"] == "buy"].groupby("ticker")["date"].apply(list)
    holds = []
    for _, s in closed.iterrows():
        prior = [b for b in buys.get(s["ticker"], []) if b <= s["date"]]
        if prior:
            holds.append((s["date"] - max(prior)).days)

    universe_note = (
        "Universe: **point-in-time** S&P 500 + 400 members (stocks that were really in the indexes on each "
        "date, including later-removed names Yahoo still has). Acquired or bankrupt names without Yahoo "
        "prices are still missing, so a little survivorship bias remains."
        if universe == "pit" else
        "Universe: **today's** S&P 500 + 400 members back-filled into the past. This plants future winners in "
        "the past (look-ahead bias) and roughly doubles CAGR; use it only to compare with old results.")
    shown = table.astype(object)
    for row in shown.index:
        shown.loc[row] = [("" if pd.isna(v) else f"{v:.2f}" if row == "Sharpe" else f"{v:.1%}")
                          for v in table.loc[row]]
    lines = [
        f"# Backtest: {eq.index[0].date()} to {eq.index[-1].date()}" + (f" ({mode_label})" if mode_label else ""),
        "",
        universe_note,
        "Pre-tax, after 0.10% exchange fee + 0.05% slippage per trade (mandate.yaml costs). Quality screen not "
        "included (no historical fundamentals). Sharpe is on excess returns over 13-week T-bills.",
        "",
        "## Summary",
        shown.rename(index={"Sharpe": "Sharpe (excess)"}).to_markdown(),
        "",
        ("\\* = fund history starts after the backtest start, so it covers a shorter span."
         if any(c.endswith("*") for c in table.columns) else ""),
        "",
        "## Grade: skill or luck? (evaluation.py)",
        *grade_lines(g),
        "",
        "## Calendar years",
        years.map(lambda v: "" if pd.isna(v) else f"{v:+.1%}").to_markdown(),
        "",
        "## Lab checks (informational: a 12-month window cannot separate skill from luck)",
        f"- Calendar years beating SPMO: {(years['vs SPMO'].dropna() > 0).sum()} of {years['vs SPMO'].notna().sum()}"
        if "vs SPMO" in years else "- Calendar years beating SPMO: no SPMO data",
        f"- Rolling 12-month windows beating SPMO: {(roll_spmo > 0).mean():.0%}" if roll_spmo is not None else "",
        f"- Rolling 12-month windows beating SPY: {(roll > 0).mean():.0%}",
        f"- Worst drawdown {table.loc['Max drawdown', 'Strategy']:.1%} against the {mandate_dd:.0%} hard limit: "
        f"{'inside' if -table.loc['Max drawdown', 'Strategy'] <= mandate_dd else 'past it'}",
        f"- Average positions held: {curve['positions'].mean():.1f}; average invested: {curve['invested'].mean():.0%}",
        f"- Time in regime risk-off: {(~curve['risk_on']).mean():.0%}; time halted by drawdown: {curve['halted'].mean():.0%}",
        "",
        "## Trading and taxes",
        f"- Annual turnover (sells / avg equity): {sells['value'].abs().sum() / eq.mean() / n_years:.0%}",
        f"- Positions opened per year: {(trades['action'] == 'buy').sum() / n_years:.0f}",
        f"- Median holding period: {np.median(holds):.0f} days" if holds else "",
        f"- Realized gains: short-term ${state['realized']['short_term']:,.0f}, "
        f"long-term ${state['realized']['long_term']:,.0f}",
        "- Exit reasons: " + ", ".join(f"{k} {v}" for k, v in reasons.items()),
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2015-01-01")
    ap.add_argument("--end", default=None)
    ap.add_argument("--universe", choices=["pit", "today"], default="pit")
    ap.add_argument("--mode", default=None, help="risk mode from risk_modes.yaml (default: the active mode)")
    ap.add_argument("--out", default="summary", help="output name: backtest_results/<out>.md (+ _equity/_trades csv); "
                                                     "a non-standard mode adds _<mode>")
    args = ap.parse_args()
    mandate = load_mandate(args.mode)
    mode = mandate["_mode"]
    if mode["name"] != "standard":
        args.out += f"_{mode['name']}"
    curve, trades, state, close = run(args.start, args.end, universe=args.universe, mode=mode["name"])
    text = report(curve, trades, state, close, universe=args.universe,
                  mode_label=f"{mode['label']} mode, {mode['version']}", mode_name=mode["name"])
    OUT_DIR.mkdir(exist_ok=True)
    suffix = "" if args.out == "summary" else f"_{args.out}"
    curve.to_csv(OUT_DIR / f"equity{suffix}.csv")
    trades.to_csv(OUT_DIR / f"trades{suffix}.csv", index=False)
    (OUT_DIR / f"{args.out}.md").write_text(text)
    print(text)
