"""Run the strategy against the Alpaca PAPER account.

  python trade_alpaca.py --check     connection + account summary; places nothing
  python trade_alpaca.py --dry-run   full decision run; prints and reports orders; places nothing
  python trade_alpaca.py             decide and submit orders to the paper account

Run once per trading day. It trades on the most recent completed session (15 minutes after its close). Orders are
DAY market orders: run while the market is open (the scheduled task runs at 12:04pm PT = 3:04pm ET) and they fill
within minutes, about an hour before that day's close (the backtest's fill price); run after the close and they
queue for the next open. Positions and cash come from Alpaca;
entry dates, highs, drawdown state and wash-sale history are kept in broker_state/.
If the monthly trades have to wait, or an order doesn't go through, the next run tries again, also for the same session.
After a refused order, the monthly review is done again with the newest prices, until every order has gone through.

Guardrails (mandate.yaml -> execution): paper keys only, kill-switch file, max orders per
run, max order size, no margin, no stacking on top of unfilled orders.

Tranched modes (risk_modes.yaml horizon.tranche_days): each tranche keeps its own shares and cash in a ledger
(tranche_ledger.py) because the broker only knows account totals. Opposite orders across tranches are crossed
internally at the signal close, the net goes to the broker, and fills are allocated back at the next run.
"""
import argparse
import copy
import json
import math
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from broker import BrokerError, PaperBroker
from data import load_prices, load_universe
import tranche_ledger as ledger
from mandate import load_mandate
from paper import (RECENT_PRICES, NotReady, append_csv, describe, load_state, quality_screen, save_state,
                   write_report)
from strategy import compute_features, decide, load_params, month_day, new_state, schedule

ROOT = Path(__file__).parent
STATE_DIR = ROOT / "broker_state"
STATE_PATH = STATE_DIR / "state.json"
REPORT_DIR = ROOT / "reports_alpaca"
UNIVERSE_REFRESH = True   # re-download the S&P 500/400 lists on the first run of each month
ET = ZoneInfo("America/New_York")


def check_guards(mandate):
    ex = mandate["execution"]
    if mandate["account"]["mode"] != "paper":
        raise SystemExit(f"mandate account.mode is {mandate['account']['mode']!r}; only 'paper' is allowed")
    if ex["paper_broker"] != "alpaca" or ex["allow_live"]:
        raise SystemExit("execution must be paper_broker: alpaca with allow_live: false")
    if (ROOT / ex["kill_switch_file"]).exists():
        raise SystemExit(f"{ex['kill_switch_file']} file present: no orders will be placed. Delete it to resume.")


def sync_state(meta, acct, positions, universe, entry_date):
    """Positions and cash from the broker, strategy metadata from the local state file.

    A position the strategy opened stays managed after its stock leaves the index: it ranks as
    ineligible and is sold at the next rebalance. Positions the strategy never opened (e.g. bought by
    hand) and that are outside the universe are left alone.
    """
    state = {k: v for k, v in meta.items() if k != "positions"}
    state["cash"] = acct["cash"]
    state["positions"], unmanaged = {}, {}
    for t, p in positions.items():
        if t not in universe and t not in meta["positions"]:
            unmanaged[t] = p
            continue
        m = meta["positions"].get(t, {})
        state["positions"][t] = {
            "shares": p["qty"], "avg_cost": p["avg_entry_price"],
            "entry_date": m.get("entry_date") or entry_date,
            "high": max(m.get("high") or 0.0, p["current_price"], p["avg_entry_price"]),
            "last_price": p["current_price"], "last_rank": m.get("last_rank"),
        }
    state["hwm"] = max(meta.get("hwm") or 0.0, acct["equity"])
    return state, unmanaged


def ensure_latest_session(broker, close, volume, min_coverage=0.9):
    """Make sure prices include the latest completed session; fill it from Alpaca if Yahoo lags."""
    session = broker.last_session()
    if close.index[-1] >= session:
        return close, volume, None
    bars = broker.daily_bars(close.columns, session)
    coverage = bars["close"].reindex(close.columns).notna().mean() if len(bars) else 0.0
    if coverage < min_coverage:
        raise SystemExit(f"Closing prices for {session.date()} aren't available yet from Yahoo or Alpaca "
                         f"({coverage:.0%} coverage). No orders placed; rerun later.")
    close = pd.concat([close, bars["close"].reindex(close.columns).to_frame(session).T])
    volume = pd.concat([volume, bars["volume"].reindex(volume.columns).to_frame(session).T])
    return close, volume, (f"Yahoo hadn't published {session.date()} closes; used Alpaca consolidated "
                           f"closes ({coverage:.0%} of stocks)")


def features(close, volume, positions, params):
    """compute_features(), also where Yahoo has no price: (the features, {stock: the days in the past without one}).

    It lacks some days for good, such as 2026-11-30 for CBSH, and in 2026 it lacked up to 22 in a row for PSKY. One is enough
    for the average of 200 days to fail, and more than 10 of the last 30 for that of the volume. The stock would be sold, or
    never bought. So on such a day a stock keeps its price and its volume. On the last day only a stock that is held gets a
    price, from the broker, because its orders need it. ready_to_rank() looks for the others.
    """
    close = close.reindex(columns=[*close, *sorted({"SPY", *positions} - {*close})])     # the rules look all of these up
    lost = close.isna() & close.ffill().notna() & close.bfill().notna()
    feat = compute_features(close.where(~lost, close.ffill()), volume.where(~lost, volume.ffill()), params)
    for t, p in positions.items():
        if pd.isna(close[t].iloc[-1]):
            feat["close"].loc[close.index[-1], t] = p["current_price"]
    return feat, {t: [str(d.date()) for d in close.index[lost[t]]] for t in close if lost[t].any()}


def is_rebalance_day(state, date, mandate):
    """Monthly by default; a temporary horizon.rebalance_override can make it daily until a date."""
    ov = mandate["horizon"].get("rebalance_override")
    if ov and ov.get("cadence") == "daily" and date <= pd.Timestamp(ov["until"]):
        return True
    return state["last_rebalance"] is None or state["last_rebalance"].to_period("M") != date.to_period("M")


def ready_to_rank(close, uni, needed=None):
    """The stock list for the monthly ranking, or NotReady.

    A stock without a price can't be ranked: held, it would be sold, and otherwise never bought. One that was taken over
    or renamed never gets a price again, and only today's S&P lists show that it is gone, so they are downloaded again.
    `needed` are the stocks that need a price. For account B that is not the whole list.
    """
    missing = [t for t in needed or ["SPY", *uni["ticker"]] if pd.isna(close.iloc[-1].get(t))]
    if missing:
        try:
            uni = load_universe(refresh=True)
        except Exception as e:
            raise NotReady(f"no price for {', '.join(missing)}, and the stock list could not be downloaded again "
                           f"({type(e).__name__}: {e})") from e
        gone = [t for t in missing if t not in {"SPY", *uni["ticker"]}]
        print(f"No price for {', '.join(missing)}, so the stock list was downloaded again. "
              f"No longer on it: {', '.join(gone) or 'none'}")
        if missing != gone:
            raise NotReady(f"no price for {', '.join(t for t in missing if t not in gone)}")
    return uni


def decide_or_wait(state, feat, i, sectors, params, mandate, screen):
    """The monthly trades. They don't buy back what an earlier try sold. If Yahoo gives no company data for a stock that they
    would buy, they wait, and only the daily checks are made. Returns (orders, context, why the monthly trades wait)."""
    before = copy.deepcopy(state)

    def may_buy(t):
        if t in before.get("sold", []):
            return False, "sold by an earlier try"
        return screen(t) if screen else (True, "")

    try:
        return *decide(state, feat, i, sectors, params, mandate, True, candidate_ok=may_buy), None
    except NotReady as e:
        state.clear()
        state.update(before)
        return *decide(state, feat, i, sectors, params, mandate, False), str(e)


def _session(order, fallback):
    ts = order.get("filled_at")
    if ts is None:
        return fallback
    return pd.Timestamp(ts).tz_convert(ET).tz_localize(None).normalize()


def _avg(values):
    values = [v for v in values if v is not None and not pd.isna(v)]
    return sum(values) / len(values) if values else None


def fills_since_last_run(broker, meta, close):
    """What Alpaca filled since the previous run, and what it cost.

    Three yardsticks per fill (buys: positive = paid more; sells: positive = received less):
      vs_open   fill vs that session's official opening price: slippage when orders fill at the open; the move since the open when they fill later in the day
      vs_close  fill vs that session's close: the shortfall against the backtest, which fills at the close
      overnight opening price vs the signal close: the market's move before the open, NOT an execution cost
    Returns (fills for the report, summary averages, rows for broker_state/fills.csv).
    """
    if meta["last_run"] is None:
        return [], None, []
    refs = {}
    log = STATE_DIR / "orders.jsonl"
    if log.exists():
        for line in log.read_text().splitlines():
            r = json.loads(line)
            if r["date"] == str(meta["last_run"].date()):
                refs[(r["ticker"], r["action"] == "buy")] = r["ref_price"]
    # The last run happened after its session's close, so fills from that session were already reported. Fills from a session
    # that isn't over yet are for the next run, which knows its close.
    orders = [o for o in broker.closed_orders(after=meta["last_run"].to_pydatetime())
              if o.get("filled_at") is None or meta["last_run"] < _session(o, None) <= close.index[-1]]
    filled = [o for o in orders if o["filled_avg_price"]]
    opens = {}
    for day in {_session(o, close.index[-1]) for o in filled}:
        symbols = sorted({o["symbol"] for o in filled if _session(o, close.index[-1]) == day})
        try:
            bars = broker.daily_bars(symbols, day)
        except Exception:   # no open prices: report the other yardsticks only
            bars = pd.DataFrame(columns=["open"])
        for t, row in bars.iterrows():
            opens[(t, day)] = float(row["open"])
    fills, rows = [], []
    for o in orders:
        is_buy = o["side"].lower() == "buy"
        t, px, ref = o["symbol"], o["filled_avg_price"], refs.get((o["symbol"], o["side"].lower() == "buy"))
        note = o["status"]
        if px:
            day, sign = _session(o, close.index[-1]), 1 if is_buy else -1
            opn = opens.get((t, day))
            cls = close.at[day, t] if day in close.index and t in close.columns else None
            cls = None if cls is None or pd.isna(cls) else float(cls)
            m = {"vs_open": sign * (px / opn - 1) if opn else None,
                 "vs_close": sign * (px / cls - 1) if cls else None,
                 "overnight": sign * (opn / ref - 1) if opn and ref else None,
                 "vs_signal_close": sign * (px / ref - 1) if ref else None}
            parts = [f"{m['vs_open']:+.2%} vs open" if m["vs_open"] is not None else None,
                     f"{m['vs_close']:+.2%} vs that day's close" if m["vs_close"] is not None else None]
            note += "".join(f"; {p}" for p in parts if p)
            rows.append({"session": day.date(), "ticker": t, "side": "buy" if is_buy else "sell",
                         "qty": o["filled_qty"], "fill_price": px, "signal_close": ref, "open": opn, "close": cls,
                         **{k: (round(v, 6) if v is not None else None) for k, v in m.items()},
                         "order_id": o.get("client_order_id")})
        fills.append({"ticker": t, "action": "buy" if is_buy else "sell", "shares": o["filled_qty"],
                      "fill_price": px or 0.0, "value": o["filled_qty"] * (px or 0.0), "exchange_fee": 0.0,
                      "reason": note})
    summary = {k: _avg(r[k] for r in rows) for k in ("vs_open", "vs_close", "overnight", "vs_signal_close")}
    summary["n"] = len(rows)
    return fills, (summary if rows else None), rows


def log_fills(rows, path):
    """Append fill-quality rows to broker_state/fills.csv, skipping orders already logged."""
    if not rows:
        return
    seen = set(pd.read_csv(path)["order_id"].astype(str)) if path.exists() else set()
    new = [r for r in rows if str(r["order_id"]) not in seen]
    append_csv(path, new)


def fill_timing(clock):
    """When this run's DAY market orders fill, from the broker clock at submission."""
    return "filling now, while the market is open" if clock["is_open"] else "filling at the next open"


def execution_line(summary, mandate):
    budget = (mandate["costs"].get("exchange_fee_bps", 0) + mandate["costs"]["assumed_slippage_bps"]) / 10_000
    fmt = lambda v: "n/a" if v is None else f"{v:+.2%}"  # noqa: E731
    return (f"- Execution ({summary['n']} fills since last run): vs the official open {fmt(summary['vs_open'])}; "
            f"vs that day's close (the backtest's fill price) {fmt(summary['vs_close'])}; the backtest budgets "
            f"{budget:.2%}. The overnight move before the open was {fmt(summary['overnight'])} "
            f"(market movement, not an execution cost).")


def trouble_lines(feat, holes, ranked, waits, refused):
    """The report's lines about missing prices and orders that didn't go through."""
    lines = []
    if pd.isna(feat["close"]["SPY"].iloc[-1]):
        lines.append("- No price for SPY, so the market regime counts as risk-off today")
    used = {"SPY", *(ranked.index if ranked is not None else ())} & {*holes}
    if used:
        days = lambda d: ", ".join(d) if len(d) < 4 else f"{len(d)} days from {d[0]} to {d[-1]}"  # noqa: E731
        lines.append("- Days without a price from Yahoo, which count as unchanged: "
                     + ", ".join(f"{t} ({days(holes[t])})" for t in sorted(used)))
    if waits:
        lines.append(f"- **The monthly trades wait:** {waits}")
    if refused:
        lines.append(f"- **Orders that didn't go through:** {', '.join(refused)}. The next run tries again")
    return lines


def pre_trade_checks(orders, state, equity, mandate):
    ex = mandate["execution"]
    if len(orders) > ex["max_orders_per_run"]:
        raise SystemExit(f"{len(orders)} orders exceeds max_orders_per_run={ex['max_orders_per_run']}; aborting")
    for o in orders:
        if o["action"] == "buy" and o["weight"] > ex["max_order_pct_equity"] + 1e-9:
            raise SystemExit(f"Buy {o['ticker']} at {o['weight']:.1%} exceeds max_order_pct_equity; aborting")
    after = {t: p["shares"] * p["last_price"] / equity for t, p in state["positions"].items()}
    for o in orders:
        after[o["ticker"]] = o["weight"]
    gross = sum(after.values())
    if gross > ex["max_gross_exposure"] + 1e-6:
        raise SystemExit(f"Projected exposure {gross:.1%} exceeds max_gross_exposure; aborting")
    return gross


def submit(broker, orders, state, feat, i, equity, date, dry_run):
    """Sells first, then buys funded only by cash + expected sale proceeds (no margin)."""
    est_cash, results, refused_sale = state["cash"], [], False
    order_rank = {"sell": 0, "trim": 1, "buy": 2}
    for o in sorted(orders, key=lambda o: order_rank[o["action"]]):
        t = o["ticker"]
        px = float(feat["close"][t].iloc[i])
        cid = f"tm-{date:%Y%m%d}-{t}-{o['action']}"
        res = {"ticker": t, "action": o["action"], "reason": o["reason"], "ref_price": px}
        try:
            if o["action"] == "sell":
                pos = state["positions"][t]
                res.update(qty=pos["shares"], notional=pos["shares"] * px)
                if not dry_run:
                    res["status"] = str(broker.close(t).status)
                est_cash += pos["shares"] * px
            elif o["action"] == "trim":
                pos = state["positions"][t]
                qty = math.floor((pos["shares"] - o["weight"] * equity / px) * 1e6) / 1e6
                if qty <= 0:
                    continue
                res.update(qty=qty, notional=qty * px)
                if not dry_run:
                    res["status"] = str(broker.sell_qty(t, qty, cid).status)
                est_cash += qty * px
            else:
                notional = min(o["weight"] * equity, est_cash * 0.995)   # buffer for the open gap
                if notional < 1:
                    res["status"] = "skipped: no cash left"
                    results.append(res)
                    continue
                if refused_sale and notional < o["weight"] * equity:     # bought too small, it would stay too small
                    res["status"] = "skipped: needs the money of a sale that didn't go through"
                    results.append(res)
                    continue
                if not broker.tradable(t):
                    res["status"] = "skipped: not tradable/fractionable on Alpaca"
                    results.append(res)
                    continue
                res["notional"] = notional
                if not dry_run:
                    res["status"] = str(broker.buy_notional(t, notional, cid).status)
                est_cash -= notional
            res.setdefault("status", "dry-run")
        except Exception as e:   # one failed order shouldn't block the others; cash isn't counted
            res["status"] = f"ERROR {type(e).__name__}: {e}"
            refused_sale = refused_sale or o["action"] != "buy"
        results.append(res)
    return results


def failed(results):
    """The stocks with an order that didn't go through."""
    return [r["ticker"] for r in results if r["status"].startswith("ERROR")]


def not_bought(state, date):
    """decide() has counted a buy as one of this month's new stocks, but it didn't go through."""
    state["new_positions"][str(date.to_period("M"))] -= 1


def update_meta(state, orders, results, feat, i, entry_date, lt_days):
    """Record what the next run needs: entry dates, highs, wash-sale dates, realized P&L."""
    ok = {(r["ticker"], r["action"]) for r in results if not str(r.get("status", "")).startswith(("ERROR", "skipped"))}
    for o in orders:
        t = o["ticker"]
        if (t, o["action"]) not in ok:
            if o["action"] == "buy":
                not_bought(state, feat["close"].index[i])
            continue
        px = float(feat["close"][t].iloc[i])
        if o["action"] in ("sell", "trim"):
            pos = state["positions"][t]
            qty = pos["shares"] if o["action"] == "sell" else next(
                r["qty"] for r in results if r["ticker"] == t and r["action"] == "trim")
            pnl = qty * (px - pos["avg_cost"])
            held = (feat["close"].index[i] - pos["entry_date"]).days
            state["realized"]["long_term" if held >= lt_days else "short_term"] += pnl
            if pnl < 0:
                state["loss_sales"][t] = feat["close"].index[i]
            if o["action"] == "sell":
                del state["positions"][t]
                state["sold"].append(t)
        else:
            state["positions"][t] = {"shares": 0.0, "avg_cost": px, "entry_date": entry_date,
                                     "high": px, "last_price": px, "last_rank": o.get("rank")}


def main(args, broker=None):
    mandate, params = load_mandate(), load_params()
    check_guards(mandate)
    try:
        broker = broker or PaperBroker()
        acct = broker.account()
        positions, open_orders, clock = broker.positions(), broker.open_orders(), broker.clock()
    except BrokerError as e:
        raise SystemExit(str(e))
    print(f"Alpaca PAPER account {acct['account']}: equity ${acct['equity']:,.2f}, cash ${acct['cash']:,.2f}, "
          f"{len(positions)} positions, {len(open_orders)} open orders, market {'OPEN' if clock['is_open'] else 'closed'}")
    if args.check:
        for t, p in sorted(positions.items()):
            print(f"  {t:<6} {p['qty']:>12.4f} sh  avg ${p['avg_entry_price']:>9.2f}  now ${p['current_price']:>9.2f}")
        return
    if open_orders and not args.dry_run:
        raise SystemExit("Unfilled orders from a previous run are still open; not stacking new ones. "
                         + ", ".join(f"{o['side']} {o['symbol']}" for o in open_orders))

    if len(schedule(mandate)) > 1:
        return run_tranched(args, broker, mandate, params, acct, positions, open_orders, clock)

    uni = load_universe(refresh_monthly=UNIVERSE_REFRESH)
    sectors = uni.set_index("ticker")["sector"]
    raw = ledger.load(STATE_PATH)
    merged_note = None
    if raw is not None and raw.get("format") == "tranches":
        meta = ledger.merge(raw)          # the account moved from a tranched mode back to one portfolio
        merged_note = f"- State: merged {len(raw['tranches'])} tranches back into one portfolio"
    else:
        meta = load_state(acct["equity"], STATE_PATH)
    if meta["last_run"] is None:
        meta = {**new_state(acct["equity"]), "pending": [], "last_run": None}
    # Strategy-held names that have left the index still need prices so they can be sold.
    held_outside = [t for t in meta["positions"] if t not in sectors.index]
    start = (pd.Timestamp.today() - pd.Timedelta(days=550)).date().isoformat()
    close, volume = load_prices(list(uni["ticker"]) + held_outside, start=start, path=RECENT_PRICES, max_age_days=0)
    close, volume, data_note = ensure_latest_session(broker, close, volume)
    feat, holes = features(close, volume, positions, params)
    i, date = len(close) - 1, close.index[-1]
    entry_date = pd.Timestamp(clock["next_open"]).tz_localize(None).normalize()

    again = meta["last_run"] is not None and meta["last_run"] >= date
    if again and not (meta.get("waits") or meta.get("refused") or args.force or args.dry_run):
        print(f"Already ran for {date.date()}. Use --force to rerun.")
        return
    state, unmanaged = sync_state(meta, acct, positions, set(sectors.index), entry_date)
    # A stock from the records that the broker no longer has was sold: the answer to the order got lost, or the last try ended
    # before it saved its records. With 0 shares it is only a purchase that was never filled.
    gone = {t: p for t, p in meta["positions"].items() if p["shares"] and t not in positions}
    state["loss_sales"].update({t: date for t, p in gone.items() if p["last_price"] < p["avg_cost"]})
    state["sold"] = [*meta.get("sold", []), *gone]      # since the monthly trades became due
    fills, exec_summary, fill_rows = fills_since_last_run(broker, meta, close)

    changes = uni.attrs.get("changes")
    due, waits = is_rebalance_day(state, date, mandate), None
    rebalance = due
    if rebalance:
        try:
            uni = ready_to_rank(close, uni)
            sectors = uni.set_index("ticker")["sector"]
        except NotReady as e:       # the stop-losses don't wait
            rebalance, waits = False, str(e)
    if rebalance:
        orders, ctx, waits = decide_or_wait(state, feat, i, sectors, params, mandate, quality_screen(params, mandate))
        rebalance = not waits
    else:
        orders, ctx = decide(state, feat, i, sectors, params, mandate, False)
    equity = ctx["equity"]
    gross = pre_trade_checks(orders, state, equity, mandate)
    recs = [describe(o, ctx["ranked"], feat, i, state, mandate, params["selection"]) for o in orders]
    results = submit(broker, orders, state, feat, i, equity, date, args.dry_run)
    refused = failed(results)

    mode = mandate["_mode"]
    extra = [f"- Broker: Alpaca **paper** account {acct['account']}; broker equity ${acct['equity']:,.2f} "
             f"vs model equity ${equity:,.2f}; projected exposure after orders {gross:.0%}",
             f"- Risk mode: {mode['label']} ({mode['version']}); set in risk_modes.yaml"]
    if data_note:
        extra.append(f"- Data: {data_note}")
    extra += trouble_lines(feat, holes, ctx["ranked"], waits, refused)
    if changes and (changes["added"] or changes["removed"]):
        extra.append(f"- Universe refreshed: {len(changes['added'])} added ({', '.join(changes['added'][:10]) or '-'}), "
                     f"{len(changes['removed'])} removed ({', '.join(changes['removed'][:10]) or '-'})")
    if held_outside:
        extra.append(f"- Held but no longer in the index (sold at the next rebalance): {', '.join(held_outside)}")
    ov = mandate["horizon"].get("rebalance_override")
    if ov and date <= pd.Timestamp(ov["until"]):
        extra.append(f"- Cadence: temporary DAILY re-ranking through {ov['until']}, then monthly")
    if exec_summary is not None:
        extra.append(execution_line(exec_summary, mandate))
    if unmanaged:
        extra.append(f"- Positions not managed by the strategy (left alone): {', '.join(unmanaged)}")
    if merged_note:
        extra.append(merged_note)
    if args.dry_run:
        extra.append("- **DRY RUN: nothing was submitted.**")
    status = {(r["ticker"], r["action"]): r.get("status") for r in results}
    for r in recs:
        r["broker_status"] = status.get((r["ticker"], r["action"]))
        r["thesis"] += f" [order: {r['broker_status']}]"

    heading = ("Orders NOT submitted (dry run)" if args.dry_run
               else f"Orders submitted (DAY market orders, {fill_timing(clock)})")
    # A dry run writes its own file directly: writing <date>.md first and renaming it would destroy
    # the real report when a dry run follows the day's real run.
    path = write_report(date, ctx, recs, state, equity, fills, mandate, report_dir=REPORT_DIR,
                        title="Alpaca paper account" + (" (DRY RUN)" if args.dry_run else ", next try" if again else ""),
                        extra_lines=extra, orders_heading=heading, add=again and not args.dry_run,
                        name=f"{date.date()}-dry-run.md" if args.dry_run else None)
    if not args.dry_run:
        update_meta(state, orders, results, feat, i, entry_date, mandate["tax"]["long_term_days"])
        done = rebalance and not refused
        if done:
            state["last_rebalance"] = date
        if done or not due:
            state["sold"] = []
        state.update(last_run=date, waits=waits, refused=refused)
        save_state(state, STATE_PATH)
        log_fills(fill_rows, STATE_DIR / "fills.csv")
        append_csv(STATE_DIR / "equity.csv", [{
            "date": date.date(), "broker_equity": round(acct["equity"], 2), "cash": round(acct["cash"], 2),
            "positions": len(positions), "drawdown": round(ctx["drawdown"], 4),
            "invested_cap": round(ctx["invested_cap"], 4), "risk_on": ctx["risk_on"], "halted": ctx["halted"],
            "spy_close": round(float(feat["close"]["SPY"].iloc[i]), 2), "orders": len(orders)}])
        with open(STATE_DIR / "orders.jsonl", "a") as f:
            for r in results:
                f.write(json.dumps({"date": str(date.date()), **r}, default=str) + "\n")
        with open(STATE_DIR / "recommendations.jsonl", "a") as f:
            for r in recs:
                f.write(json.dumps(r, default=str) + "\n")
    print(f"{date.date()}: {'rebalance' if rebalance else 'risk check'}, {len(orders)} orders "
          f"({'dry run' if args.dry_run else 'submitted'}). Report: {os.path.relpath(path, ROOT)}")
    if waits:
        print(f"The monthly trades wait: {waits}")
    for r in results:
        print(f"  {r['action']:<5} {r['ticker']:<6} ${r.get('notional', 0):>10,.2f}  {r.get('status')}")


# ---------------------------------------------------------------- tranched modes

def _report_ctx(ctxs, book):
    total = sum(c["equity"] for c in ctxs)
    hwm = sum(st["hwm"] for st in book["tranches"])
    return {"equity": total, "drawdown": 1 - total / hwm if hwm else 0.0,
            "invested_cap": sum(c["invested_cap"] for c in ctxs) / len(ctxs),
            "risk_on": ctxs[0]["risk_on"], "halted": any(c["halted"] for c in ctxs),
            "ranked": next((c["ranked"] for c in ctxs if c["ranked"] is not None), None)}


def run_tranched(args, broker, mandate, params, acct, positions, open_orders, clock):
    """One run of a tranched mode: update each tranche's ledger from fills, let every tranche decide (due tranches
    rebalance), cross opposite orders internally, send the net to the broker, and report."""
    days, mode, lt_days = schedule(mandate), mandate["_mode"], mandate["tax"]["long_term_days"]
    n = len(days)
    if open_orders and not args.dry_run:
        raise SystemExit("Unfilled orders from a previous run are still open; not stacking new ones. "
                         + ", ".join(f"{o['side']} {o['symbol']}" for o in open_orders))
    uni = load_universe(refresh_monthly=UNIVERSE_REFRESH)
    changes = uni.attrs.get("changes")
    sectors = uni.set_index("ticker")["sector"]
    clock_open = pd.Timestamp(clock["next_open"]).tz_localize(None).normalize()

    raw = ledger.load(STATE_PATH)
    held_before = ledger.held_tickers(raw) if raw and raw.get("format") == "tranches" else list((raw or {}).get("positions", {}))
    held_outside = [t for t in held_before if t not in sectors.index]
    start = (pd.Timestamp.today() - pd.Timedelta(days=550)).date().isoformat()
    close, volume = load_prices(list(uni["ticker"]) + held_outside, start=start, path=RECENT_PRICES, max_age_days=0)
    close, volume, data_note = ensure_latest_session(broker, close, volume)
    feat, holes = features(close, volume, positions, params)
    i, date = len(close) - 1, close.index[-1]

    notes, migration = [], None
    if raw is None:
        book = {"format": "tranches", "mode": mode["name"], "tranche_days": days, "last_run": None, "open_orders": [],
                "tranches": [new_state(acct["cash"] / n) for _ in days]}
    elif raw.get("format") != "tranches":
        single = raw if raw.get("last_run") is not None else {**new_state(acct["equity"]), "last_run": None}
        single, _ = sync_state({**new_state(0), **single}, acct, positions, set(sectors.index) | set(single.get("positions", {})),
                               clock_open)
        book = ledger.split(single, n, days, mode["name"])
        migration = (f"- State: split the one-portfolio account into {n} equal tranches (every position, the cash and "
                     "the high-water mark divided equally; costs, entry dates and highs kept)")
    elif len(raw["tranches"]) != n or raw.get("tranche_days") != days:
        book = ledger.split(ledger.merge(raw), n, days, mode["name"])
        migration = f"- State: tranche schedule changed to days {days}; tranches merged and re-split"
    else:
        book = raw
    again = book.get("last_run") is not None and book["last_run"] >= date
    if again and not (book.get("waits") or book.get("refused") or args.force or args.dry_run):
        print(f"Already ran for {date.date()}. Use --force to rerun.")
        return

    fills, exec_summary, fill_rows = fills_since_last_run(broker, {"last_run": book.get("last_run")}, close)
    if book.get("open_orders") and book.get("last_run") is not None:
        closed = broker.closed_orders(after=book["last_run"].to_pydatetime())
        notes += ledger.allocate_fills(book, closed, lambda o: _session(o, date), lt_days, today=date)
    notes += ledger.reconcile(book, positions, acct["cash"])
    managed = set(ledger.held_tickers(book))
    unmanaged = sorted(t for t in positions if t not in managed)

    if migration or raw is None:
        # Right after a split, a tranche whose day already passed this month waits for next month; otherwise a switch
        # made late in a month would rebalance every tranche at once and undo the staggering.
        for j, st in enumerate(book["tranches"]):
            if int(month_day(close.index)[i]) > days[j]:
                st["last_rebalance"] = date
    # Tranches follow their own schedule; the temporary daily re-ranking override applies to one-portfolio modes only
    # (re-ranking every tranche daily would put them all on the same day and undo the staggering).
    ov = mandate["horizon"].get("rebalance_override")
    override_skipped = bool(ov and ov.get("cadence") == "daily" and date <= pd.Timestamp(ov["until"]))
    mday = int(month_day(close.index)[i])
    due_flags, waits = [ledger.due(st, days[j], mday, date, False) for j, st in enumerate(book["tranches"])], None
    if any(due_flags):
        try:
            uni = ready_to_rank(close, uni)
            sectors = uni.set_index("ticker")["sector"]
        except NotReady as e:       # the stop-losses don't wait
            waits = str(e)
    screen, orders_all, ctxs, switched = None, [], [], []
    for j, st in enumerate(book["tranches"]):
        for t, p in st["positions"].items():
            px = positions.get(t, {}).get("current_price")
            p["last_price"] = float(px) if px else p.get("last_price", p["avg_cost"])
        is_due = due_flags[j] and not waits
        if is_due and screen is None:
            screen = quality_screen(params, mandate)
        if is_due and st.get("transition"):
            # Switch this tranche's inherited holdings to what a fresh tranche of this mode would hold today.
            orders, ctx = decide(st, feat, i, sectors, params, mandate, False)
            fresh = {**new_state(ctx["equity"]), "loss_sales": dict(st["loss_sales"])}
            target, _, waits = decide_or_wait(fresh, feat, i, sectors, params, mandate, screen)
            if not waits:
                ctx["ranked"] = _["ranked"]
                prices_now = {t: float(feat["close"][t].iloc[i]) for t in set(st["positions"]) | {o["ticker"] for o in target}
                              if t in feat["close"]}
                orders = ledger.transition_orders(st, target, prices_now, ctx["equity"])
                switched.append(j)
        elif is_due:
            orders, ctx, waits = decide_or_wait(st, feat, i, sectors, params, mandate, screen)
        else:
            orders, ctx = decide(st, feat, i, sectors, params, mandate, False)
        due_flags[j] = is_due and not waits
        orders_all.append(orders)
        ctxs.append(ctx)

    equities = [c["equity"] for c in ctxs]
    total_eq = sum(equities)
    tickers = {o["ticker"] for orders in orders_all for o in orders}
    ref = {t: float(feat["close"][t].iloc[i]) for t in tickers}
    crosses, border = ledger.plan(orders_all, book["tranches"], ref, equities)

    ex = mandate["execution"]
    if len(border) > ex["max_orders_per_run"]:
        raise SystemExit(f"{len(border)} orders exceeds max_orders_per_run={ex['max_orders_per_run']}; aborting")
    for o in border:
        if o["side"] == "buy" and o["notional"] > ex["max_order_pct_equity"] * total_eq + 1e-6:
            raise SystemExit(f"Buy {o['ticker']} ${o['notional']:,.0f} exceeds max_order_pct_equity; aborting")
    after = {t: sum(st["positions"].get(t, {}).get("shares", 0.0) for st in book["tranches"]) * float(feat["close"][t].iloc[i])
             for t in managed}
    for o in border:
        after[o["ticker"]] = after.get(o["ticker"], 0.0) + (o["notional"] if o["side"] == "buy" else -o["qty"] * o["ref_price"])
    gross = sum(max(v, 0.0) for v in after.values()) / total_eq
    if gross > ex["max_gross_exposure"] + 1e-6:
        raise SystemExit(f"Projected exposure {gross:.1%} exceeds max_gross_exposure; aborting")

    stamp = pd.Timestamp.now(tz=ET).strftime("%H%M%S")
    results, new_open = [], []
    for o in sorted(border, key=lambda o: o["side"] != "sell"):
        t, cid = o["ticker"], f"tt-{date:%Y%m%d}-{stamp}-{o['ticker']}-{o['side']}"
        res = {"ticker": t, "action": o["side"], "ref_price": o["ref_price"], "client_order_id": cid,
               "tranches": [a["tranche"] + 1 for a in o["allocations"]],
               "reason": "; ".join(sorted({a["order"]["reason"] for a in o["allocations"]}))}
        try:
            if o["side"] == "sell":
                held = sum(st["positions"].get(t, {}).get("shares", 0.0) for st in book["tranches"])
                qty = positions.get(t, {}).get("qty", o["qty"]) if o["qty"] >= held - 1e-6 else o["qty"]
                qty = math.floor(qty * 1e6) / 1e6
                res.update(qty=qty, notional=qty * o["ref_price"])
                if not args.dry_run:
                    res["status"] = str(broker.sell_qty(t, qty, cid).status)
            else:
                if not broker.tradable(t):
                    res["status"] = "skipped: not tradable/fractionable on Alpaca"
                    results.append(res)
                    continue
                res["notional"] = o["notional"]
                if not args.dry_run:
                    res["status"] = str(broker.buy_notional(t, o["notional"], cid).status)
            res.setdefault("status", "dry-run")
            if not args.dry_run:
                new_open.append({"cid": cid, "ticker": t, "side": o["side"], "ref_price": o["ref_price"],
                                 "date": str(date.date()),
                                 "allocations": [{"tranche": a["tranche"], "amount": a["amount"], "rank": a.get("rank")}
                                                 for a in o["allocations"]]})
        except Exception as e:   # one failed order shouldn't block the others
            res["status"] = f"ERROR {type(e).__name__}: {e}"
        results.append(res)
    refused = failed(results)

    # recommendations: one per tranche order, with what happened to it
    status_of = {(r["ticker"], r["action"]): r.get("status") for r in results}
    crossed = {(c["ticker"], s["tranche"]) for c in crosses for s in c["sellers"]} | \
              {(c["ticker"], b["tranche"]) for c in crosses for b in c["buyers"]}
    recs = []
    for j, orders in enumerate(orders_all):
        for o in orders:
            r = describe(o, ctxs[j]["ranked"], feat, i, book["tranches"][j], mandate, params["selection"])
            side = "buy" if o["action"] == "buy" else "sell"
            how = "crossed internally" if (o["ticker"], j) in crossed and (o["ticker"], side) not in status_of else \
                f"order: {status_of.get((o['ticker'], side), 'n/a')}"
            r["tranche"] = j + 1
            r["thesis"] += f" [tranche {j + 1}; {how}]"
            recs.append(r)

    ctx = _report_ctx(ctxs, book)
    nxt = []
    for j, d in enumerate(days):
        st = book["tranches"][j]
        done = due_flags[j] or (st.get("last_rebalance") is not None and st["last_rebalance"].to_period("M") == date.to_period("M"))
        if due_flags[j]:
            when = "switched today" if j in switched else "rebalanced today"
        elif waits and ledger.due(st, d, mday, date, False):
            when = "waits"
        elif mday < d:
            when = f"{'switches' if st.get('transition') else 'rebalances'} on trading day {d}"
        elif st.get("transition"):
            when = f"switches on trading day {d} of next month"
        else:
            when = "rebalanced this month" if done else f"due on trading day {d}"
        nxt.append(f"| {j + 1} | day {d} | ${equities[j]:,.0f} | {1 - st['cash'] / equities[j]:.0%} | "
                   f"{len(st['positions'])} | {when} |")
    extra = [f"- Broker: Alpaca **paper** account {acct['account']}; broker equity ${acct['equity']:,.2f} vs ledger equity "
             f"${total_eq:,.2f}; projected exposure after orders {gross:.0%}",
             f"- Risk mode: {mode['label']} ({mode['version']}); {n} tranches rebalancing on trading days "
             f"{', '.join(map(str, days))} of each month (today is trading day {mday}); set in risk_modes.yaml"]
    if migration:
        extra.append(migration)
    if data_note:
        extra.append(f"- Data: {data_note}")
    extra += trouble_lines(feat, holes, ctx["ranked"], waits, refused)
    if changes and (changes["added"] or changes["removed"]):
        extra.append(f"- Universe refreshed: {len(changes['added'])} added, {len(changes['removed'])} removed")
    if override_skipped:
        extra.append(f"- Cadence: the temporary daily re-ranking (through {ov['until']}) applies to one-portfolio modes; "
                     "each tranche keeps its own day")
    for j in switched:
        extra.append(f"- Tranche {j + 1} switched its inherited holdings to this mode today (rebalance day {days[j]})")
    waiting = [j + 1 for j, st in enumerate(book["tranches"]) if st.get("transition") and j not in switched]
    if waiting:
        extra.append(f"- Tranches {', '.join(map(str, waiting))} keep their inherited holdings until their own rebalance "
                     "day (stops and exclusions still apply every day)")
    if exec_summary is not None:
        extra.append(execution_line(exec_summary, mandate))
    for note in notes:
        extra.append(f"- Ledger: {note}")
    if crosses:
        extra.append("- Crossed internally at the signal close (no broker trade): " + "; ".join(
            f"{c['qty']:.4f} {c['ticker']} at ${c['price']:,.2f} from tranche "
            f"{'/'.join(str(s['tranche'] + 1) for s in c['sellers'])} to {'/'.join(str(b['tranche'] + 1) for b in c['buyers'])}"
            for c in crosses))
    if unmanaged:
        extra.append(f"- Positions not managed by the strategy (left alone): {', '.join(unmanaged)}")
    if args.dry_run:
        extra.append("- **DRY RUN: nothing was submitted.**")
    extra += ["", "| tranche | rebalance day | equity | invested | positions | this month |", "|---|---|---|---|---|---|", *nxt]

    heading = ("Orders NOT submitted (dry run)" if args.dry_run
               else f"Tranche decisions (net orders sent as DAY market orders, {fill_timing(clock)})")
    view = ledger.merge(book)
    path = write_report(date, ctx, recs, view, total_eq, fills, mandate, report_dir=REPORT_DIR,
                        title="Alpaca paper account" + (" (DRY RUN)" if args.dry_run else ", next try" if again else ""),
                        extra_lines=extra, orders_heading=heading, add=again and not args.dry_run,
                        name=f"{date.date()}-dry-run.md" if args.dry_run else None)
    if not args.dry_run:
        ledger.apply_crosses(book, crosses, date, lt_days)
        for r in results:
            if r["action"] == "buy" and r["status"].startswith(("ERROR", "skipped")):
                for j in {t - 1 for t in r["tranches"]} - {*switched}:
                    not_bought(book["tranches"][j], date)
        for j, flag in enumerate(due_flags):
            if flag and not refused:
                book["tranches"][j]["last_rebalance"] = date
                book["tranches"][j].pop("transition", None)
        book["open_orders"] = book.get("open_orders", []) + new_open
        book.update(last_run=date, mode=mode["name"], tranche_days=days, waits=waits, refused=refused)
        book.pop("migrated_from_single", None)
        ledger.save(book, STATE_PATH)
        log_fills(fill_rows, STATE_DIR / "fills.csv")
        append_csv(STATE_DIR / "equity.csv", [{
            "date": date.date(), "broker_equity": round(acct["equity"], 2), "cash": round(acct["cash"], 2),
            "positions": len(positions), "drawdown": round(ctx["drawdown"], 4),
            "invested_cap": round(ctx["invested_cap"], 4), "risk_on": ctx["risk_on"], "halted": ctx["halted"],
            "spy_close": round(float(feat["close"]["SPY"].iloc[i]), 2), "orders": len(results)}])
        with open(STATE_DIR / "orders.jsonl", "a") as f:
            for r in results:
                f.write(json.dumps({"date": str(date.date()), **r}, default=str) + "\n")
            for c in crosses:
                f.write(json.dumps({"date": str(date.date()), "ticker": c["ticker"], "action": "cross", "qty": c["qty"],
                                    "ref_price": c["price"], "status": "crossed internally",
                                    "from": [s["tranche"] + 1 for s in c["sellers"]],
                                    "to": [b["tranche"] + 1 for b in c["buyers"]]}) + "\n")
        with open(STATE_DIR / "recommendations.jsonl", "a") as f:
            for r in recs:
                f.write(json.dumps(r, default=str) + "\n")
    print(f"{date.date()}: {sum(due_flags)} of {n} tranches rebalanced, {len(results)} net orders, {len(crosses)} crosses "
          f"({'dry run' if args.dry_run else 'submitted'}). Report: {os.path.relpath(path, ROOT)}")
    if waits:
        print(f"The monthly trades wait: {waits}")
    for r in results:
        print(f"  {r['action']:<5} {r['ticker']:<6} ${r.get('notional', 0):>10,.2f}  tranches {r['tranches']}  {r.get('status')}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true", help="connection check only")
    g.add_argument("--dry-run", action="store_true", help="decide but submit nothing")
    ap.add_argument("--force", action="store_true", help="rerun even if already run today")
    main(ap.parse_args())
