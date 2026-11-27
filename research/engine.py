"""Research copy of the agent's backtest loop with hooks for variant testing.

decide() is copied from strategy.py with four optional hooks; with every hook left at its
default it reproduces strategy.decide exactly (checked by verify_against_original()).

Hooks:
  stop_fn(position, ticker, i) -> reason or None   replaces the fixed % stop / trailing stop
  cap_fn(i, equity_history)    -> float            extra invested cap on rebalance days (vol targeting)
  member_fn(date)              -> set of tickers   point-in-time universe (others are not rankable)
  fill='close'|'open'                               next day's close (backtest default) or next open (live)
"""
import copy
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from strategy import _invested_cap, excluded_tickers, execute, mark_to_market, new_state, rank, risk_on, weights  # noqa: E402


def decide(state, feat, i, sectors, params, mandate, rebalance, stop_fn=None, extra_cap=None, exclude=()):
    date = feat["close"].index[i]
    prices = feat["close"].iloc[i]
    equity = mark_to_market(state, prices)
    w = weights(state, equity)
    risk, pf, tax = mandate["risk"], mandate["portfolio"], mandate["tax"]
    sel = params["selection"]
    regime_on = risk_on(feat, i, params)
    cap, drawdown = _invested_cap(state, equity, date, regime_on, mandate)
    if rebalance:
        cap = min(cap, 1 - pf["cash"]["target"])
        if not regime_on:
            cap = min(cap, params["regime"]["risk_off_invested"])
        if extra_cap is not None:
            cap = min(cap, extra_cap)

    orders, selling = [], set()

    def sell(t, reason, **extra):
        orders.append({"ticker": t, "action": "sell", "weight": 0.0, "reason": reason, **extra})
        selling.add(t)

    excluded = excluded_tickers(mandate, date)
    for t, p in state["positions"].items():
        if t in excluded:
            sell(t, f"excluded: {excluded[t]}")
            continue
        if stop_fn is not None:
            why = stop_fn(p, t, i)
            if why:
                sell(t, why)
            continue
        px = p["last_price"]
        if px <= p["avg_cost"] * (1 - risk["position_stop_loss"]):
            sell(t, f"stop_loss: down {px / p['avg_cost'] - 1:.0%} from cost")
        elif px <= p["high"] * (1 - risk["position_trailing_stop"]):
            sell(t, f"trailing_stop: down {px / p['high'] - 1:.0%} from high")

    tol = risk["cap_tolerance"]
    ranked = None
    if rebalance or sum(w.values()) > cap + tol:
        ranked = rank(feat, i, sectors, params, mandate,
                      exclude=list(excluded) + list(exclude))
        for t, p in state["positions"].items():
            p["last_rank"] = int(ranked.at[t, "rank"]) if t in ranked.index else None

    if rebalance:
        for t, p in state["positions"].items():
            if t in selling:
                continue
            held = (date - p["entry_date"]).days
            rk = p["last_rank"]
            if rk is not None and rk <= sel["hold_rank_max"]:
                continue
            reason = "trend_broken: below 200-day average or ineligible" if rk is None \
                else f"rank_decay: rank {rk} > {sel['hold_rank_max']}"
            if held < mandate["horizon"]["min_hold_days"]:
                continue
            gain = p["last_price"] > p["avg_cost"]
            to_lt = tax["long_term_days"] - held
            if gain and 0 < to_lt <= tax["defer_window_days"]:
                continue
            sell(t, reason)

    after = {t: wt for t, wt in w.items() if t not in selling}
    trims = {}
    if rebalance:
        for t, wt in after.items():
            if wt > pf["position_size"]["drift_trim_threshold"]:
                trims[t] = (pf["position_size"]["max_weight"], f"drift_trim: weight {wt:.1%}")
                after[t] = pf["position_size"]["max_weight"]

    invested = sum(after.values())
    if invested > cap + tol:
        regime_cut = rebalance and not regime_on and cap == params["regime"]["risk_off_invested"]
        why = "regime_risk_off" if regime_cut else ("vol_target" if extra_cap is not None and cap == extra_cap
                                                    else "drawdown_ladder")
        weakest = sorted(after, key=lambda t: state["positions"][t]["last_rank"] or 10**6, reverse=True)
        if why == "vol_target":
            # scale every holding down proportionally instead of selling the weakest outright
            scale = cap / invested
            for t in after:
                trims[t] = (after[t] * scale, f"vol_target: cap {cap:.0%}")
                after[t] *= scale
            invested = cap
        for t in weakest:
            if invested <= cap + 1e-9:
                break
            if invested - after[t] >= cap - 1e-9:
                trims.pop(t, None)
                sell(t, f"{why}: cap {cap:.0%} invested (drawdown {drawdown:.0%})")
                invested -= after.pop(t)
            else:
                new_w = after[t] - (invested - cap)
                trims[t] = (new_w, f"{why}: cap {cap:.0%} invested")
                after[t], invested = new_w, cap
    for t, (wt, reason) in trims.items():
        orders.append({"ticker": t, "action": "trim", "weight": wt, "reason": reason})

    if rebalance and not state["halted"] and ranked is not None and not ranked.empty:
        held = list(after)
        room = cap - invested
        month = str(date.to_period("M"))
        opened = state.setdefault("new_positions", {})
        new_allowed = max(risk["max_new_positions_per_month"] - opened.get(month, 0),
                          pf["positions"]["min"] - len(held))
        slots = min(sel["target_positions"] - len(held), new_allowed)
        base_w = (1 - pf["cash"]["target"]) / sel["target_positions"]
        if extra_cap is not None:
            base_w = min(base_w, cap / sel["target_positions"]) if extra_cap < 1 - pf["cash"]["target"] else base_w
        median_vol = ranked["vol"].median()
        size = pf["position_size"]
        sector_w = {}
        for t in held:
            s = sectors.get(t)
            sector_w[s] = sector_w.get(s, 0) + after[t]
        chosen = list(held)
        window = feat["rets"].iloc[max(0, i - 251): i + 1]
        for t, r in ranked.iterrows():
            if slots <= 0 or room < size["min_weight"] or r["rank"] > sel["entry_rank_max"]:
                break
            if t in state["positions"]:
                continue
            last_loss = state["loss_sales"].get(t)
            if last_loss is not None and (date - last_loss).days < tax["wash_sale_days"]:
                continue
            raw = base_w * median_vol / r["vol"] if sel["weighting"] == "inverse_vol" else base_w
            target = float(np.clip(raw, size["min_weight"], size["max_weight"]))
            target = min(target, room, pf["sector"]["max_weight"] - sector_w.get(r["sector"], 0))
            if target < size["min_weight"]:
                continue
            if chosen:
                corr = window[chosen].corrwith(window[t]).max()
                if pd.notna(corr) and corr > pf["correlation"]["max_pairwise"]:
                    continue
            orders.append({"ticker": t, "action": "buy", "weight": target, "reason": "new_entry",
                           "rank": int(r["rank"]), "score": float(r["score"]), "note": ""})
            chosen.append(t)
            sector_w[r["sector"]] = sector_w.get(r["sector"], 0) + target
            room -= target
            slots -= 1
            opened[month] = opened.get(month, 0) + 1

    context = {"date": date, "equity": equity, "drawdown": drawdown, "invested_cap": cap,
               "risk_on": regime_on, "halted": state["halted"], "ranked": ranked}
    return orders, context


def run(feat, sectors, params, mandate, start, end=None, fill="close", opens=None, stop_fn=None,
        cap_fn=None, member_fn=None, rebalance_rule="monthly", capital=100_000):
    close = feat["close"]
    dates = close.index
    i0 = dates.searchsorted(pd.Timestamp(start))
    i1 = len(dates) - 1 if end is None else dates.searchsorted(pd.Timestamp(end), side="right") - 1
    state = new_state(capital)
    pending, log, rows, prev = [], [], [], None
    eq_hist = []
    for i in range(i0, i1 + 1):
        d = dates[i]
        if pending:
            px = opens.iloc[i].fillna(close.iloc[i]) if fill == "open" else close.iloc[i]
            execute(state, pending, px, d, mandate, log)
        if callable(rebalance_rule):
            rebalance = rebalance_rule(dates, i)
        elif rebalance_rule == "daily":
            rebalance = True
        elif rebalance_rule == "weekly":
            rebalance = prev is None or d.isocalendar()[1] != prev.isocalendar()[1]
        else:
            rebalance = prev is None or d.month != prev.month
        prev = d
        extra = cap_fn(i, eq_hist) if (cap_fn is not None and rebalance) else None
        excl = ()
        if member_fn is not None and rebalance:
            mem = member_fn(d)
            excl = [t for t in sectors.index if t not in mem]
        pending, ctx = decide(state, feat, i, sectors, params, mandate, rebalance, stop_fn=stop_fn,
                              extra_cap=extra, exclude=excl)
        eq_hist.append(ctx["equity"])
        rows.append({"date": d, "equity": ctx["equity"], "invested": 1 - state["cash"] / ctx["equity"],
                     "positions": len(state["positions"]), "risk_on": ctx["risk_on"]})
    return pd.DataFrame(rows).set_index("date"), pd.DataFrame(log), state


def verify_against_original():
    """Default hooks must reproduce backtest.run() to the cent."""
    import warnings
    warnings.filterwarnings("ignore")
    from backtest import run as orig_run
    from data import load_prices, load_universe
    from mandate import load_mandate
    from strategy import compute_features, load_params
    m, p = load_mandate("standard"), load_params("standard")
    uni = load_universe()
    close, volume = load_prices(uni["ticker"])
    feat = compute_features(close, volume, p)
    a, _, _, _ = orig_run("2015-01-01", params=copy.deepcopy(p), mandate=copy.deepcopy(m), universe="today")
    b, _, _ = run(feat, uni.set_index("ticker")["sector"], copy.deepcopy(p), copy.deepcopy(m), "2015-01-01")
    diff = (a["equity"] - b["equity"]).abs().max()
    print(f"max equity difference vs original engine: ${diff:.6f}")
    return diff < 1e-6


if __name__ == "__main__":
    ok = verify_against_original()
    print("IDENTICAL" if ok else "MISMATCH")
