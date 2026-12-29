"""Paper trader: run once per trading day after the US close (4:15pm ET or later).

Each run:
  1. Fills yesterday's pending orders at today's close (+ slippage), like the backtest.
  2. Checks stops and the drawdown ladder; on the first run of a month, re-ranks and rebalances.
  3. Saves new pending orders and writes reports/<date>.md with every recommendation.

Nothing is sent to a broker. State lives in paper/.

Usage: python paper.py [--force]
"""
import argparse
import json
import time
import warnings
from pathlib import Path

import pandas as pd

from data import DATA_DIR, PAUSE, load_prices, load_universe
from mandate import load_mandate
from strategy import compute_features, decide, execute, load_params, mark_to_market, new_state, weights

warnings.filterwarnings("ignore", message=".*OpenSSL.*")
import yfinance as yf  # noqa: E402

ROOT = Path(__file__).parent
PAPER_DIR, REPORT_DIR = ROOT / "paper", ROOT / "reports"
STATE_PATH = PAPER_DIR / "state.json"
RECENT_PRICES = DATA_DIR / "prices_recent.pkl"
SOURCES = ("Yahoo Finance adjusted daily prices; Wikipedia S&P 500/400 constituent lists; "
           "Yahoo Finance fundamentals snapshot (quality screen)")


# ---------------------------------------------------------------- state I/O

def save_state(state, path=STATE_PATH):
    def enc(o):
        if isinstance(o, pd.Timestamp):
            return o.isoformat()
        raise TypeError(type(o))
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(state, default=enc, indent=2))


def load_state(capital, path=STATE_PATH):
    if not path.exists():
        s = new_state(capital)
        s.update(pending=[], last_run=None)
        return s
    s = json.loads(path.read_text())
    ts = lambda v: pd.Timestamp(v) if v else None  # noqa: E731
    for p in s["positions"].values():
        p["entry_date"] = ts(p["entry_date"])
    s["loss_sales"] = {k: ts(v) for k, v in s["loss_sales"].items()}
    for k in ("halted_since", "last_rebalance", "last_run"):
        s[k] = ts(s.get(k))
    return s


def append_csv(path, rows):
    if rows:
        df = pd.DataFrame(rows)
        df.to_csv(path, mode="a", header=not path.exists(), index=False)


# ---------------------------------------------------------------- screens

class NotReady(Exception):
    """Why the monthly trades have to wait."""


def company_data(t):
    """Yahoo's data on a company, or NotReady. It is asked twice, because it sometimes gives none, or only a part. The part
    with the margins also has the sector, and that one is there for every company."""
    for pause in (PAUSE, 0):
        try:
            info, why = yf.Ticker(t).info, "an incomplete answer"
        except Exception as e:
            info, why = {}, f"{type(e).__name__}: {e}"
        if info.get("sector"):
            return info
        if pause:
            time.sleep(pause)
    raise NotReady(f"no company data for {t} from Yahoo ({why})")


def quality_screen(params, mandate):
    q, min_cap = params["quality_screen"], mandate["universe"]["min_market_cap_usd"]
    cache = {}

    def check(t):
        if t in cache:
            return cache[t]
        info = company_data(t)
        cap, om = info.get("marketCap"), info.get("operatingMargins")
        fcf, de = info.get("freeCashflow"), info.get("debtToEquity")
        fails = []
        if cap is None or cap < min_cap:
            fails.append("market cap below minimum")
        if q["require_positive_operating_margin"] and (om is None or om <= 0):
            fails.append("operating margin not positive")
        if q["require_positive_free_cash_flow"] and fcf is not None and fcf <= 0:
            fails.append("negative free cash flow")
        if de is not None and de / 100 > q["max_debt_to_equity"]:
            fails.append(f"debt/equity {de / 100:.1f}x")
        note = (f"mkt cap ${cap / 1e9:.0f}B, op margin {om:.0%}" if cap and om is not None else "")
        cache[t] = (not fails, "; ".join(fails) or note)
        return cache[t]

    return check if q["enabled"] else None


def earnings_soon(t, date, days):
    """Best-effort flag if the next earnings date is within `days` trading days."""
    try:
        dates = yf.Ticker(t).calendar.get("Earnings Date") or []
    except Exception:
        return None
    horizon = pd.bdate_range(date, periods=days + 1)[-1]
    for d in dates:
        d = pd.Timestamp(d)
        if date < d <= horizon:
            return d.date().isoformat()
    return None


# ---------------------------------------------------------------- recommendations

def describe(o, ranked, feat, i, state, mandate, sel):
    """Fill every field the mandate's recommendation_format requires."""
    t, risk = o["ticker"], mandate["risk"]
    px = float(feat["close"][t].iloc[i])
    r = ranked.loc[t] if ranked is not None and t in ranked.index else None
    rec = {"date": feat["close"].index[i].date().isoformat(), "ticker": t, "action": o["action"],
           "target_weight": round(o["weight"], 4), "price": round(px, 2),
           "time_horizon_months": "1-6", "sources": SOURCES}
    if o["action"] == "buy":
        rk = int(r["rank"])
        rec["thesis"] = (
            f"Ranks #{rk} of {len(ranked)} eligible stocks on price momentum: "
            f"{r['mom_long']:+.0%} over 12 months and {r['mom_mid']:+.0%} over 6 months (ex. last month), "
            f"trading {px / r['sma'] - 1:+.0%} vs its 200-day average. Momentum stocks tend to keep "
            f"outperforming for 1-6 months. Fundamentals check: {o.get('note') or 'n/a'}.")
        rec["invalidation"] = (
            f"Closes below its 200-day average (now ${r['sma']:.2f}) or drops out of the top "
            f"{sel['hold_rank_max']} at a monthly review.")
        rec["stop_price"] = round(px * (1 - risk["position_stop_loss"]), 2)
        rec["confidence"] = "high" if rk <= 10 else "medium" if rk <= 25 else "low"
        risks = [f"{r['sector']} sector", f"{r['vol']:.0%} annualized volatility",
                 "momentum reversals are sudden and often hit many holdings at once "
                 "(e.g. AI/power names fell 15-30% on 2025-01-27)"]
        er = earnings_soon(t, feat["close"].index[i], risk["earnings_window_days"])
        if er:
            risks.append(f"EARNINGS {er}, within {risk['earnings_window_days']} trading days")
        rec["key_risks"] = "; ".join(risks)
    else:
        p = state["positions"][t]
        rec["thesis"] = f"Exit/reduce: {o['reason']}"
        rec["invalidation"] = "n/a (exit)"
        rec["stop_price"] = None
        rec["confidence"] = "rule-based"
        held = (feat["close"].index[i] - p["entry_date"]).days
        gain = px / p["avg_cost"] - 1
        term = "long-term" if held >= mandate["tax"]["long_term_days"] else "short-term"
        rec["key_risks"] = f"Realizes a {term} {'gain' if gain >= 0 else 'loss'} of {gain:+.1%} after {held} days"
    return rec


def write_report(date, ctx, recs, state, equity, fills, mandate, report_dir=REPORT_DIR,
                 title="Paper portfolio", extra_lines=(),
                 orders_heading="New orders (fill at next trading day's close)", name=None, add=False):
    """add: below the report that is there already, instead of in its place."""
    report_dir.mkdir(exist_ok=True)
    w = weights(state, equity) if equity else {}
    lines = [
        f"# {title}: {date.date()}",
        "",
        "Simulated trades from a rules-based strategy. Not investment advice.",
        *extra_lines,
        "",
        f"- Equity: ${equity:,.0f} (cash ${state['cash']:,.0f}, invested {1 - state['cash'] / equity:.0%})",
        f"- Drawdown from high: {ctx['drawdown']:.1%}; invested cap today: {ctx['invested_cap']:.0%}",
        f"- Market regime: {'risk-on' if ctx['risk_on'] else 'RISK-OFF (SPY below 200-day)'}"
        + ("; HALTED by drawdown limit" if ctx["halted"] else ""),
        f"- Realized P&L to date: short-term ${state['realized']['short_term']:,.0f}, "
        f"long-term ${state['realized']['long_term']:,.0f}",
        "",
    ]
    if fills:
        lines += ["## Filled today (orders from the previous run)", "",
                  pd.DataFrame(fills)[["ticker", "action", "shares", "fill_price", "value",
                                       "exchange_fee", "reason"]]
                  .round(2).to_markdown(index=False), ""]
    lines += [f"## {orders_heading}", ""]
    if recs:
        for r in recs:
            lines += [f"### {r['action'].upper()} {r['ticker']} to {r['target_weight']:.1%}",
                      f"- **Thesis:** {r['thesis']}",
                      f"- **Invalidation:** {r['invalidation']}",
                      f"- **Stop price:** {r['stop_price'] if r['stop_price'] else 'n/a'}",
                      f"- **Confidence:** {r['confidence']} (signal strength, not a probability)",
                      f"- **Key risks:** {r['key_risks']}",
                      f"- **Horizon:** {r['time_horizon_months']} months · **Sources:** {r['sources']}", ""]
    else:
        lines += ["None.", ""]
    if state["positions"]:
        rows = [{"ticker": t, "weight": f"{w[t]:.1%}", "cost": round(p["avg_cost"], 2),
                 "last": round(p["last_price"], 2), "P&L": f"{p['last_price'] / p['avg_cost'] - 1:+.1%}",
                 "stop": round(max(p["avg_cost"] * (1 - mandate["risk"]["position_stop_loss"]),
                                   p["high"] * (1 - mandate["risk"]["position_trailing_stop"])), 2),
                 "held since": p["entry_date"].date(), "rank": p.get("last_rank")}
                for t, p in sorted(state["positions"].items(), key=lambda kv: -w[kv[0]])]
        lines += ["## Holdings", "", pd.DataFrame(rows).to_markdown(index=False), ""]
    path = report_dir / (name or f"{date.date()}.md")
    if add and path.exists():
        lines = [path.read_text(), "", *lines]
    path.write_text("\n".join(lines))
    return path


# ---------------------------------------------------------------- main

def main(force=False):
    mandate, params = load_mandate(), load_params()
    if mandate["account"]["mode"] != "paper":
        raise SystemExit(f"mandate account.mode is {mandate['account']['mode']!r}, not 'paper'")
    if len(mandate["horizon"].get("tranche_days") or [1]) > 1:
        raise SystemExit("The active risk mode uses tranches, which paper.py does not support; use backtest.py.")
    uni = load_universe()
    sectors = uni.set_index("ticker")["sector"]
    start = (pd.Timestamp.today() - pd.Timedelta(days=550)).date().isoformat()
    close, volume = load_prices(uni["ticker"], start=start, path=RECENT_PRICES, max_age_days=0)
    feat = compute_features(close, volume, params)
    i, date = len(close) - 1, close.index[-1]

    state = load_state(mandate["account"]["paper_capital_usd"])
    if state["last_run"] is not None and state["last_run"] >= date and not force:
        print(f"Already ran for {date.date()}. Use --force to rerun.")
        return

    fills = []
    if state["pending"]:
        execute(state, state["pending"], close.iloc[i], date, mandate, fills)
        state["pending"] = []

    rebalance = state["last_rebalance"] is None or state["last_rebalance"].to_period("M") != date.to_period("M")
    screen = quality_screen(params, mandate) if rebalance else None
    orders, ctx = decide(state, feat, i, sectors, params, mandate, rebalance, candidate_ok=screen)
    if rebalance:
        state["last_rebalance"] = date
    equity = mark_to_market(state, close.iloc[i])
    recs = [describe(o, ctx["ranked"], feat, i, state, mandate, params["selection"]) for o in orders]

    state["pending"] = orders
    state["last_run"] = date
    save_state(state)
    append_csv(PAPER_DIR / "trades.csv", fills)
    append_csv(PAPER_DIR / "equity.csv", [{
        "date": date.date(), "equity": round(equity, 2), "cash": round(state["cash"], 2),
        "positions": len(state["positions"]), "drawdown": round(ctx["drawdown"], 4),
        "risk_on": ctx["risk_on"], "halted": ctx["halted"]}])
    with open(PAPER_DIR / "recommendations.jsonl", "a") as f:
        for r in recs:
            f.write(json.dumps(r) + "\n")
    path = write_report(date, ctx, recs, state, equity, fills, mandate)
    print(f"{date.date()}: equity ${equity:,.0f}, {len(fills)} fills, {len(orders)} new orders "
          f"({'rebalance' if rebalance else 'risk check'}). Report: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    main(ap.parse_args().force)
