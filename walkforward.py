"""Walk-forward optimization engine for the momentum strategy.

For each fold:
  1. TRAIN: backtest every parameter combo on the 12-month training window (starting flat)
     and score it (net-of-cost Sharpe by default).
  2. TEST:  trade the winning combo on the next 3 months, which the optimizer never saw.
Only test-window returns are stitched into the out-of-sample equity curve.

Two fold modes:
  carry: the portfolio carries across folds; the new fold's parameters take over from its
         first day. Realistic for a strategy that holds stocks 1-6 months.
  flat:  every test window starts in cash and is liquidated on its last day, so no position
         leaks between folds. Stricter, but pays extra trading costs every quarter.

Universe: point-in-time S&P 500 + 400 membership by default (see backtest.py); --today-universe
reproduces the original, look-ahead-biased runs.

Risk mode: --mode standard|riskx2 sets the base rules the grid is tuned around (risk_modes.yaml); the
hold-rank grid scales with the mode's target number of positions.

Usage: python walkforward.py [--mode riskx2] [--today-universe]  (runs the default grid and prints the fold table)
"""
import copy
import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from strategy import (book_step, excluded_tickers, execute, mark_to_market, merge_book, month_day, new_book,
                      rank, schedule)

SIGNAL_MIXES = {
    "Raw momentum 60/40": {"risk_adjust_long": False,
                           "weights": {"long_momentum": 0.6, "mid_momentum": 0.4, "low_volatility": 0.0}},
    "Risk-adjusted 60/40": {"risk_adjust_long": True,
                            "weights": {"long_momentum": 0.6, "mid_momentum": 0.4, "low_volatility": 0.0}},
    "Pure 12-1": {"risk_adjust_long": False,
                  "weights": {"long_momentum": 1.0, "mid_momentum": 0.0, "low_volatility": 0.0}},
    "6-1 heavy 30/70": {"risk_adjust_long": False,
                        "weights": {"long_momentum": 0.3, "mid_momentum": 0.7, "low_volatility": 0.0}},
    "Momentum + low-vol": {"risk_adjust_long": True,
                           "weights": {"long_momentum": 0.5, "mid_momentum": 0.3, "low_volatility": 0.2}},
}
HOLD_RANKS = [50, 75, 100, 150]
OBJECTIVES = ("Sharpe", "CAGR", "Calmar")


@dataclass(frozen=True)
class Combo:
    mix: str
    hold_rank_max: int
    regime: bool

    @property
    def label(self):
        return f"{self.mix} · hold top {self.hold_rank_max} · regime {'on' if self.regime else 'off'}"

    def apply(self, base_params, mandate):
        p = copy.deepcopy(base_params)
        mix = SIGNAL_MIXES[self.mix]
        p["signals"]["risk_adjust_long"] = mix["risk_adjust_long"]
        p["signals"]["weights"] = dict(mix["weights"])
        p["selection"]["hold_rank_max"] = self.hold_rank_max
        if not self.regime:
            p["regime"]["risk_off_invested"] = 1 - mandate["portfolio"]["cash"]["target"]
        return p


def build_grid(mixes, hold_ranks, regimes):
    return [Combo(m, h, r) for m, h, r in itertools.product(mixes, hold_ranks, regimes)]


@dataclass
class Fold:
    n: int
    train_start: pd.Timestamp
    train_end: pd.Timestamp
    test_start: pd.Timestamp
    test_end: pd.Timestamp
    i_train: tuple
    i_test: tuple


def make_folds(dates, start, end, train_months=12, test_months=3, min_test_days=5):
    """Rolling folds: train [t, t+12m), test [t+12m, t+15m), then step t forward 3 months."""
    start, end = pd.Timestamp(start), min(pd.Timestamp(end), dates[-1])
    last = dates.searchsorted(end, side="right") - 1
    folds, t0 = [], start
    while True:
        test_start = t0 + pd.DateOffset(months=train_months)
        test_stop = test_start + pd.DateOffset(months=test_months)
        i_tr0, i_te0 = dates.searchsorted(t0), dates.searchsorted(test_start)
        i_te1 = min(dates.searchsorted(test_stop) - 1, last)
        if i_te0 > last or i_te1 - i_te0 + 1 < min_test_days:
            break
        folds.append(Fold(len(folds) + 1, dates[i_tr0], dates[i_te0 - 1], dates[i_te0], dates[i_te1],
                          (i_tr0, i_te0 - 1), (i_te0, i_te1)))
        t0 += pd.DateOffset(months=test_months)
    return folds


def simulate(feat, sectors, params, mandate, i0, i1, book, pending=None, first_rebalance=True,
             liquidate_at_end=False, log=None, universe_fn=None):
    """Run the strategy day by day over [i0, i1]. Orders fill at the next day's close.
    book: list of tranche states (strategy.new_book); a single state is treated as a one-tranche book.
    universe_fn(date) -> set of eligible tickers (point-in-time membership); None = all of `sectors`.
    Returns (equity series, book, pending orders per tranche)."""
    if isinstance(book, dict):
        book = [book]
    dates, close = feat["close"].index, feat["close"]
    days, mday = schedule(mandate), month_day(dates)
    pending = [list(p) for p in pending] if pending else [[] for _ in book]
    equity = []
    for i in range(i0, i1 + 1):
        d, px = dates[i], close.iloc[i]
        if liquidate_at_end and i == i1:
            for j, st in enumerate(book):
                n0 = len(log) if log is not None else 0
                if pending[j]:
                    execute(st, pending[j], px, d, mandate, log)
                exits = [{"ticker": t, "action": "sell", "weight": 0.0, "reason": "fold_end: liquidate"}
                         for t in st["positions"]]
                execute(st, exits, px, d, mandate, log)
                if log is not None:
                    for row in log[n0:]:
                        row["tranche"] = j
            equity.append(sum(mark_to_market(st, px) for st in book))
            pending = [[] for _ in book]
            break
        pending, ctx = book_step(book, pending, feat, i, sectors, params, mandate, days, mday, log,
                                 universe=universe_fn(d) if universe_fn else None,
                                 force_first=(i == i0 and first_rebalance))
        equity.append(ctx["equity"])
    return pd.Series(equity, index=dates[i0:i0 + len(equity)]), book, pending


def _costs(book):
    return sum(st.get("costs", {}).get("fees", 0.0) + st.get("costs", {}).get("slippage", 0.0) for st in book)


def metrics(equity):
    r = equity.pct_change().dropna()
    if len(r) < 2 or r.std() == 0:
        return {"CAGR": 0.0, "Volatility": 0.0, "Sharpe": np.nan, "Max drawdown": 0.0, "Calmar": np.nan}
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1 / 365.25)
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1
    max_dd = (equity / equity.cummax() - 1).min()
    return {
        "CAGR": cagr,
        "Volatility": r.std() * np.sqrt(252),
        "Sharpe": r.mean() / r.std() * np.sqrt(252),
        "Max drawdown": max_dd,
        "Calmar": cagr / abs(max_dd) if max_dd < 0 else np.nan,
    }


def score(equity, objective):
    v = metrics(equity)[objective]
    return -np.inf if pd.isna(v) else v


def run_walk_forward(feat, sectors, base_params, mandate, folds, grid, capital,
                     objective="Sharpe", carry=True, hindsight=True, on_progress=None, universe_fn=None):
    """Returns a dict with the stitched OOS equity, fold table, trades and comparisons."""
    total = len(folds) * (len(grid) + 1) + (len(grid) if hindsight else 0) + 1
    step = 0

    def tick(text):
        nonlocal step
        step += 1
        if on_progress:
            on_progress(step / total, text)

    state, pending, prev_equity = new_book(capital, mandate), None, float(capital)
    pieces, rows, trades = [], [], []
    for f in folds:
        scores = {}
        for c in grid:
            eq, _, _ = simulate(feat, sectors, c.apply(base_params, mandate), mandate,
                                *f.i_train, new_book(capital, mandate), universe_fn=universe_fn)
            scores[c] = score(eq, objective)
            tick(f"Fold {f.n}/{len(folds)} · training {c.label}")
        best = max(grid, key=lambda c: scores[c])

        costs0 = _costs(state) if carry else 0.0
        if not carry:
            state, pending = new_book(prev_equity, mandate), None
        log = []
        eq, state, pending = simulate(
            feat, sectors, best.apply(base_params, mandate), mandate, *f.i_test, state, pending,
            first_rebalance=(not carry) or f.n == 1, liquidate_at_end=not carry, log=log,
            universe_fn=universe_fn)
        tick(f"Fold {f.n}/{len(folds)} · blind test with {best.label}")

        # Stitch: returns relative to the previous fold's ending equity, so only OOS days count.
        pieces.append(pd.concat([pd.Series([prev_equity]), eq.reset_index(drop=True)]).pct_change()
                      .iloc[1:].set_axis(eq.index))
        spy = feat["close"]["SPY"]
        rows.append({
            "Fold": f.n,
            "Train": f"{f.train_start.date()} → {f.train_end.date()}",
            "Test": f"{f.test_start.date()} → {f.test_end.date()}",
            "Chosen parameters": best.label,
            f"Train {objective}": scores[best],
            "Test return": eq.iloc[-1] / prev_equity - 1,
            "SPY test return": spy.iloc[f.i_test[1]] / spy.iloc[f.i_test[0] - 1] - 1,
            "Trades": len(log),
            "Fees + slippage": _costs(state) - costs0,
        })
        for t in log:
            t["fold"] = f.n
        trades += log
        prev_equity = float(eq.iloc[-1])

    base_day = feat["close"].index[folds[0].i_test[0] - 1]
    oos = capital * (1 + pd.concat(pieces)).cumprod()
    oos = pd.concat([pd.Series([float(capital)], index=[base_day]), oos])
    span = (folds[0].i_test[0], folds[-1].i_test[1])

    curves = {"Walk-forward OOS": oos}
    for b in ("SPY", "QQQ"):
        px = feat["close"][b].iloc[span[0] - 1: span[1] + 1]
        curves[f"{b} buy & hold"] = capital * px / px.iloc[0]

    static, _, _ = simulate(feat, sectors, base_params, mandate, *span, new_book(capital, mandate),
                            universe_fn=universe_fn)
    curves["Fixed rules (no re-tuning)"] = static
    tick("Fixed-parameter comparison")

    hindsight_label = None
    if hindsight:
        best_eq, best_score = None, -np.inf
        for c in grid:
            eq, _, _ = simulate(feat, sectors, c.apply(base_params, mandate), mandate, *span, new_book(capital, mandate),
                                universe_fn=universe_fn)
            s = score(eq, objective)
            if s > best_score:
                best_eq, best_score, hindsight_label = eq, s, c.label
            tick(f"Hindsight comparison · {c.label}")
        curves["Hindsight-optimized (in-sample)"] = best_eq

    fold_df = pd.DataFrame(rows)
    return {
        "curves": curves,
        "folds": fold_df,
        "trades": pd.DataFrame(trades),
        "state": merge_book(state),
        "hindsight_label": hindsight_label,
        "final_params": best.apply(base_params, mandate),
        "final_label": best.label,
    }


def latest_screen(feat, sectors, params, mandate, top=40, universe=None):
    """What the screener picks on the last available day with the given parameters.
    universe: the tickers tradable today (the live list); None = all of `sectors`."""
    i = len(feat["close"]) - 1
    r = rank(feat, i, sectors, params, mandate,
             exclude=list(excluded_tickers(mandate, feat["close"].index[i])), universe=universe)
    return r.head(top)


if __name__ == "__main__":
    import argparse
    import sys
    import time
    from pathlib import Path

    from data import load_backtest_data, load_prices, load_universe, pit_eligible
    from mandate import load_mandate
    from strategy import compute_features, load_params

    ap = argparse.ArgumentParser(description="Walk-forward backtest (same engine as app.py)")
    ap.add_argument("--start", default="2018-01-01")
    ap.add_argument("--end", default=None)
    ap.add_argument("--flat", action="store_true", help="start each fold in cash instead of carrying positions")
    ap.add_argument("--capital", type=float, default=100_000)
    ap.add_argument("--today-universe", action="store_true",
                    help="back-fill today's index members (look-ahead biased; for comparison only)")
    ap.add_argument("--mode", default=None, help="risk mode from risk_modes.yaml (default: the active mode)")
    a = ap.parse_args()

    mandate, params = load_mandate(a.mode), load_params(a.mode)
    mode = mandate["_mode"]["name"]
    if a.today_universe:
        uni = load_universe()
        sectors = uni.set_index("ticker")["sector"]
        close, volume = load_prices(uni["ticker"])
        universe_fn = None
    else:
        close, volume, sectors, membership = load_backtest_data()
        universe_fn = pit_eligible(membership, mandate)
    feat = compute_features(close, volume, params)
    folds = make_folds(close.index, a.start, a.end or close.index[-1])
    scale = params["selection"]["target_positions"] / 18      # standard holds ~18 names
    holds = [int(round(50 * scale)), int(round(100 * scale))]
    grid = build_grid(["Raw momentum 60/40", "Risk-adjusted 60/40", "6-1 heavy 30/70"], holds, [True, False])
    t = time.time()
    res = run_walk_forward(feat, sectors, params, mandate, folds, grid, a.capital, carry=not a.flat,
                           on_progress=lambda p, s: print(f"\r{p:5.0%} {s[:70]:<70}", end="", file=sys.stderr),
                           universe_fn=universe_fn)
    print(f"\n{len(folds)} folds x {len(grid)} combos in {time.time() - t:.0f}s", file=sys.stderr)

    out = Path(__file__).with_name("backtest_results")
    out.mkdir(exist_ok=True)
    tag = (f"walkforward_{a.start}{'' if mode == 'standard' else '_' + mode}{'_flat' if a.flat else ''}"
           f"{'_today-universe' if a.today_universe else ''}")
    pd.DataFrame({k: v for k, v in res["curves"].items() if v is not None}).to_csv(out / f"{tag}_equity.csv")
    res["folds"].to_csv(out / f"{tag}_folds.csv", index=False)
    res["trades"].to_csv(out / f"{tag}_trades.csv", index=False)

    oos = res["curves"]["Walk-forward OOS"]
    print(f"Blind test span: {oos.index[0].date()} to {oos.index[-1].date()}, "
          f"{len(folds)} folds, {'flat' if a.flat else 'carry'} mode\n")
    for name, c in res["curves"].items():
        m = metrics(c)
        print(f"{name:<36} CAGR {m['CAGR']:6.1%}  Sharpe {m['Sharpe']:.2f}  MaxDD {m['Max drawdown']:6.1%}  "
              f"final ${c.iloc[-1]:,.0f}")
    yearly = pd.DataFrame({n: c.resample("YE").last() for n, c in res["curves"].items()
                           if n in ("Walk-forward OOS", "SPY buy & hold", "QQQ buy & hold")})
    yearly = pd.concat([pd.DataFrame([{n: c.iloc[0] for n, c in res["curves"].items() if n in yearly}],
                                     index=[oos.index[0]]), yearly]).pct_change().iloc[1:]
    yearly.index = [f"{d.year}{' (part)' if d.year in (oos.index[0].year, oos.index[-1].year) else ''}"
                    for d in yearly.index]
    print("\nCalendar-year returns:\n" + yearly.map(lambda v: f"{v:+.1%}").to_string())
    f = res["folds"]
    print(f"\nFolds beating SPY: {(f['Test return'] > f['SPY test return']).sum()} of {len(f)}; "
          f"best {f['Test return'].max():+.1%}, worst {f['Test return'].min():+.1%}")
    print(f"Trades: {len(res['trades'])}; fees + slippage: ${f['Fees + slippage'].sum():,.0f}")
    print("Winning parameters: " + "; ".join(f"{k} x{v}" for k, v in f["Chosen parameters"].value_counts().items()))
    print(f"Hindsight-best combo: {res['hindsight_label']}")
