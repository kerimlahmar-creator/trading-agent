"""Momentum Walk-Forward Lab.

Run:  .venv/bin/streamlit run app.py --server.port 8502
"""
import copy
import time
import warnings
from datetime import date

warnings.filterwarnings("ignore", message=".*OpenSSL.*")

import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from data import load_backtest_data, load_universe  # noqa: E402
import modes as risk_modes  # noqa: E402
from mandate import load_mandate  # noqa: E402
from strategy import compute_features, load_params  # noqa: E402
from walkforward import (HOLD_RANKS, OBJECTIVES, SIGNAL_MIXES, build_grid, latest_screen,  # noqa: E402
                         make_folds, metrics, run_walk_forward)

TRAIN_BLUE, TEST_ORANGE = "#1f77b4", "#ff7f0e"
LINE_STYLES = {
    "Walk-forward OOS": dict(color=TEST_ORANGE, width=3),
    "SPY buy & hold": dict(color="#8c8c8c", width=1.6),
    "QQQ buy & hold": dict(color="#7f7fd5", width=1.6),
    "Fixed rules (no re-tuning)": dict(color="#2ca02c", width=1.6, dash="dot"),
    "Hindsight-optimized (in-sample)": dict(color="#d62728", width=1.6, dash="dash"),
}

st.set_page_config(page_title="Momentum Walk-Forward Lab", page_icon="📈", layout="wide")


@st.cache_resource(show_spinner="Loading point-in-time S&P 500 + 400 membership and daily prices…")
def load_all():
    params = load_params()
    close, volume, sectors, membership = load_backtest_data()
    feat = compute_features(close, volume, params)
    return sectors, feat, membership, frozenset(load_universe()["ticker"])


sectors, feat, membership, today_members = load_all()
base_params, base_mandate = load_params(), load_mandate()
last_day = feat["close"].index[-1].date()

def url_date(key, default):
    """Optional ?start=YYYY-MM-DD / ?end=YYYY-MM-DD in the URL presets the sidebar dates."""
    try:
        return min(max(date.fromisoformat(st.query_params[key]), date(2015, 1, 1)), last_day)
    except (KeyError, ValueError):
        return default


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("⚙️ Configuration")
    mode_names = list(risk_modes.modes())
    mode = st.selectbox("Risk mode", mode_names, index=mode_names.index(risk_modes.active_mode()),
                        format_func=lambda m: f"{risk_modes.mode_info(m).get('label', m)} ({risk_modes.mode_info(m).get('version', '')})",
                        help="risk_modes.yaml: Standard is the base rules; Risk x2 doubles every risk limit.")
    base_params, base_mandate = load_params(mode), load_mandate(mode)
    c1, c2 = st.columns(2)
    start = c1.date_input("Start", url_date("start", date(2018, 1, 1)), min_value=date(2015, 1, 1),
                          max_value=last_day)
    end = c2.date_input("End", url_date("end", last_day), min_value=start, max_value=last_day)
    capital = st.number_input("Starting capital ($)", 1_000, 10_000_000,
                              int(base_mandate["account"]["paper_capital_usd"]), step=1_000)

    st.subheader("Walk-forward windows")
    train_m = st.number_input("Training window (months)", 3, 36, 12)
    test_m = st.number_input("Blind test window (months)", 1, 12, 3)
    objective = st.selectbox("Optimize for (on training window)", OBJECTIVES, index=0)
    carry = st.radio("Between folds", ["Carry positions", "Start each fold flat"], index=0,
                     help="Carry: the portfolio continues and new parameters take over. "
                          "Flat: every test window starts in cash and is liquidated at its end.") \
        == "Carry positions"

    st.subheader("Parameter grid")
    mixes = st.multiselect("Signal mix", list(SIGNAL_MIXES),
                           ["Raw momentum 60/40", "Risk-adjusted 60/40", "6-1 heavy 30/70"])
    hold_scale = base_params["selection"]["target_positions"] / 18
    hold_choices = sorted({int(round(h * hold_scale)) for h in HOLD_RANKS})
    holds = st.multiselect("Keep holding while rank ≤", hold_choices, [int(round(50 * hold_scale)), int(round(100 * hold_scale))])
    regimes = st.multiselect("Market regime filter", ["On", "Off"], ["On", "Off"])

    st.subheader("Friction (every trade)")
    fee_pct = st.number_input("Exchange fee (%)", 0.0, 1.0, 0.10, step=0.01, format="%.2f")
    slip_pct = st.number_input("Slippage (%)", 0.0, 1.0, 0.05, step=0.01, format="%.2f")

    hindsight = st.checkbox("Also run hindsight-optimized comparison", True)
    pit = st.toggle("Point-in-time universe (honest)", True,
                    help="On: only stocks that were in the S&P 500/400 on each date. Off: today's members "
                         "back-filled into the past, which plants future winners in the backtest "
                         "(look-ahead bias, roughly doubled CAGR in research/REPORT.md).")
    universe_fn = membership.members_on if pit else (lambda d: today_members)
    grid = build_grid(mixes, holds, [r == "On" for r in regimes])
    folds = make_folds(feat["close"].index, start, end, train_m, test_m)
    st.caption(f"{len(folds)} folds × {len(grid)} combos = {len(folds) * len(grid):,} training backtests")
    run = st.button("🚀 Run Walk-Forward", type="primary", width="stretch",
                    disabled=not grid or not folds)

# ---------------------------------------------------------------- header
st.title("📈 Momentum Walk-Forward Lab")
st.caption(f"Screener-selected US large/mid caps · optimize on a {train_m}-month rolling window, "
           f"trade the next {test_m} months blind · only out-of-sample returns are stitched · "
           f"{fee_pct:.2f}% exchange fee + {slip_pct:.2f}% slippage on every buy and sell")

with st.expander("Strategy rules"):
    st.markdown(f"""
**Screener (every month):** S&P 500 + S&P 400 members *as of that date* (point-in-time), price ≥ $5, 30-day average dollar volume
≥ $20M, trading above the 200-day average, and not up more than 40% in the last month.

**Ranking:** blend of 12-month and 6-month price momentum, both skipping the most recent month
(the *signal mix* sets the blend). Buy from the top 40, equal weight (~5.3%), 15–20 stocks.

**Portfolio limits (mandate.yaml):** max 8% per stock, 25% per sector, pairwise correlation ≤ 0.8,
5% cash target, at most 5 new names per month once 15 are held.

**Exits:** −20% from cost, −25% trailing from the high, falls below the 200-day average, or rank drops
below the *keep holding* threshold. Drawdown ladder: −22% → max 75% invested, −30% → 50% and halt buys.
*Regime filter on:* max 60% invested while SPY is below its 200-day average.

**Execution:** signals on the close, fills at the **next** day's close. Every fill pays
{slip_pct:.2f}% slippage on price plus a {fee_pct:.2f}% exchange fee on notional.

**Walk-forward:** each fold backtests every grid combo on the training window (starting flat), picks
the best by **{objective}**, then trades it on the following blind window. Price history before the
start date is used only to compute the 12-month lookbacks.

**Hindsight-optimized** = the single best combo chosen on the whole test span. It isn't achievable in
real time; the gap between it and the walk-forward line is roughly what curve-fitting would have fooled you by.
""")
if pit:
    st.info("Point-in-time universe: each month only stocks that were really in the S&P 500/400 then are "
            "eligible, including names removed since. Acquired or bankrupt names without Yahoo prices are still "
            "missing, so a little survivorship bias remains.", icon="ℹ️")
else:
    st.warning("Today's index members back-filled into the past: future winners are planted in the backtest "
               "(look-ahead bias). Use only to compare with old results.", icon="⚠️")

# ---------------------------------------------------------------- Gantt
if folds:
    rows = []
    for f in folds:
        rows.append({"Fold": f"Fold {f.n:02d}", "Window": "Training", "Start": f.train_start,
                     "Finish": f.train_end + pd.Timedelta(days=1)})
        rows.append({"Fold": f"Fold {f.n:02d}", "Window": "Blind test", "Start": f.test_start,
                     "Finish": f.test_end + pd.Timedelta(days=1)})
    gantt = px.timeline(pd.DataFrame(rows), x_start="Start", x_end="Finish", y="Fold", color="Window",
                        color_discrete_map={"Training": TRAIN_BLUE, "Blind test": TEST_ORANGE})
    gantt.update_yaxes(autorange="reversed", title=None)
    gantt.update_layout(height=max(320, 18 * len(folds) + 120), margin=dict(l=10, r=10, t=40, b=10),
                        legend=dict(orientation="h", y=1.04, x=0, title=None),
                        title="Walk-forward windows")
    st.plotly_chart(gantt)

# ---------------------------------------------------------------- run
config = (str(start), str(end), capital, train_m, test_m, objective, carry, tuple(c.label for c in grid), fee_pct, slip_pct,
          hindsight, pit, mode)
if run:
    mandate = copy.deepcopy(base_mandate)
    mandate["costs"]["exchange_fee_bps"] = fee_pct * 100
    mandate["costs"]["assumed_slippage_bps"] = slip_pct * 100
    bar = st.progress(0.0, text="Starting…")
    t0 = time.time()
    result = run_walk_forward(feat, sectors, base_params, mandate, folds, grid, capital, objective,
                              carry=carry, hindsight=hindsight,
                              on_progress=lambda p, text: bar.progress(min(p, 1.0), text=text),
                              universe_fn=universe_fn)
    bar.progress(1.0, text=f"Done: {len(folds)} folds in {time.time() - t0:.0f}s")
    result["mandate"] = mandate
    st.session_state["wf"] = (config, result)

if "wf" not in st.session_state:
    st.info("Configure the backtest in the sidebar and press **Run Walk-Forward**.")
    st.stop()

ran_config, res = st.session_state["wf"]
if ran_config != config:
    st.info("Settings changed since the last run. Showing previous results; press **Run Walk-Forward** "
            "to update.")

curves, fold_df, trades, state = res["curves"], res["folds"], res["trades"], res["state"]
oos = curves["Walk-forward OOS"]
m, spy_m = metrics(oos), metrics(curves["SPY buy & hold"])

# ---------------------------------------------------------------- headline metrics
k = st.columns(3) + st.columns(3)
k[0].metric("OOS CAGR", f"{m['CAGR']:.1%}", f"{m['CAGR'] - spy_m['CAGR']:+.1%} vs SPY")
k[1].metric("Sharpe", f"{m['Sharpe']:.2f}", f"{m['Sharpe'] - spy_m['Sharpe']:+.2f} vs SPY")
k[2].metric("Max drawdown", f"{m['Max drawdown']:.1%}", f"{m['Max drawdown'] - spy_m['Max drawdown']:+.1%} vs SPY")
k[3].metric("Final equity", f"${oos.iloc[-1]:,.0f}")
k[4].metric("Folds beating SPY", f"{(fold_df['Test return'] > fold_df['SPY test return']).mean():.0%}")
k[5].metric("Fees + slippage paid", f"${fold_df['Fees + slippage'].sum():,.0f}", f"{len(trades):,} trades",
            delta_color="off")

# ---------------------------------------------------------------- equity chart
log_y = st.toggle("Log scale", False)
fig = go.Figure()
for f in folds:
    fig.add_vrect(x0=f.test_start, x1=f.test_end, fillcolor=TEST_ORANGE,
                  opacity=0.05 if f.n % 2 else 0.1, line_width=0, layer="below")
for name, c in curves.items():
    if c is None:
        continue
    label = name if name != "Hindsight-optimized (in-sample)" else f"{name}: {res['hindsight_label']}"
    fig.add_trace(go.Scatter(x=c.index, y=c.values, name=label, mode="lines", line=LINE_STYLES[name],
                             hovertemplate="%{x|%Y-%m-%d}<br>$%{y:,.0f}<extra>" + name + "</extra>"))
fig.update_layout(title="Walk-Forward Out-of-Sample equity (shaded bands = blind test windows)",
                  height=650, hovermode="x unified", margin=dict(l=10, r=10, t=50, b=10),
                  legend=dict(orientation="h", y=-0.08, x=0), yaxis_title="Portfolio value ($)")
fig.update_yaxes(type="log" if log_y else "linear", tickprefix="$", tickformat=",.0f")
st.plotly_chart(fig)

dd = oos / oos.cummax() - 1
spy = curves["SPY buy & hold"]
dd_fig = go.Figure([
    go.Scatter(x=dd.index, y=dd.values, name="Walk-forward OOS", fill="tozeroy", line=dict(color=TEST_ORANGE)),
    go.Scatter(x=spy.index, y=(spy / spy.cummax() - 1).values, name="SPY", line=dict(color="#8c8c8c", width=1)),
])
dd_fig.update_layout(title="Drawdown", height=260, margin=dict(l=10, r=10, t=40, b=10), hovermode="x unified",
                     legend=dict(orientation="h", y=1.15, x=0.7))
dd_fig.update_yaxes(tickformat=".0%")
st.plotly_chart(dd_fig)

# ---------------------------------------------------------------- comparison + folds
st.subheader("Comparison")
comp = pd.DataFrame({name: metrics(c) for name, c in curves.items() if c is not None}).T
st.dataframe(comp.style.format({"CAGR": "{:.1%}", "Volatility": "{:.1%}", "Sharpe": "{:.2f}",
                                "Max drawdown": "{:.1%}", "Calmar": "{:.2f}"}), width="stretch")

st.subheader("Folds")
obj_col = [c for c in fold_df.columns if c.startswith("Train ")][0]
st.dataframe(
    fold_df.style.format({obj_col: "{:.2f}", "Test return": "{:+.1%}", "SPY test return": "{:+.1%}",
                          "Fees + slippage": "${:,.0f}"})
    .map(lambda v: "color: #2ca02c" if v > 0 else "color: #d62728", subset=["Test return"]),
    width="stretch", hide_index=True, height=min(38 * len(fold_df) + 40, 600))

chosen = fold_df["Chosen parameters"].value_counts()
st.caption("Parameter stability, i.e. how often each combo won a fold: "
           + " · ".join(f"{k} ×{v}" for k, v in chosen.items())
           + ". A walk-forward result that's close to the fixed-parameter line means the edge "
             "doesn't depend on tuning.")

# ---------------------------------------------------------------- screener + holdings
left, right = st.columns(2)
with left:
    st.subheader(f"Screener today ({last_day})")
    st.caption(f"Top 40 using the latest fold's parameters: {res['final_label']}")
    scr = latest_screen(feat, sectors, res["final_params"], res["mandate"], universe=today_members)
    scr = scr.reset_index(names="Ticker")[["rank", "Ticker", "sector", "mom_long", "mom_mid", "vol", "close"]]
    scr.columns = ["Rank", "Ticker", "Sector", "12-1 mo return", "6-1 mo return", "Volatility", "Close"]
    st.dataframe(scr.style.format({"12-1 mo return": "{:+.0%}", "6-1 mo return": "{:+.0%}",
                                   "Volatility": "{:.0%}", "Close": "${:,.2f}"}),
                 hide_index=True, width="stretch", height=420)
with right:
    st.subheader("Walk-forward portfolio at end")
    last_px = feat["close"].iloc[-1]
    pos = pd.DataFrame([{"Ticker": t, "Sector": sectors.get(t), "Shares": p["shares"],
                         "Value": p["shares"] * last_px[t], "P&L": last_px[t] / p["avg_cost"] - 1,
                         "Since": p["entry_date"].date()} for t, p in state["positions"].items()])
    if pos.empty:
        st.write("All cash.")
    else:
        pos["Weight"] = pos["Value"] / oos.iloc[-1]
        st.dataframe(pos.sort_values("Weight", ascending=False)[["Ticker", "Sector", "Weight", "P&L", "Since"]]
                     .style.format({"Weight": "{:.1%}", "P&L": "{:+.1%}"}),
                     hide_index=True, width="stretch", height=420)

st.subheader("Trade log")
if not trades.empty:
    st.caption(f"Exchange fees \\${trades['exchange_fee'].sum():,.0f} + slippage "
               f"\\${trades['slippage'].sum():,.0f} across {len(trades):,} fills.")
    st.dataframe(trades[["fold", "date", "ticker", "action", "shares", "close", "fill_price", "value",
                         "exchange_fee", "slippage", "realized_pnl", "reason"]]
                 .style.format({"shares": "{:,.2f}", "close": "${:,.2f}", "fill_price": "${:,.2f}",
                                "value": "${:,.0f}", "exchange_fee": "${:,.2f}", "slippage": "${:,.2f}",
                                "realized_pnl": "${:,.0f}", "date": lambda d: d.date()}),
                 hide_index=True, width="stretch", height=400)
    st.download_button("Download trades CSV", trades.to_csv(index=False), "walkforward_trades.csv", "text/csv")
