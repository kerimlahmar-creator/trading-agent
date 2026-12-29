"""Strategy rules shared by the backtest and the paper trader.

decide() looks at the portfolio and market on one day and returns orders.
execute() fills orders against prices and updates the portfolio state.
Everything here is deterministic: same data in, same orders out.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

import modes as risk_modes

PARAMS_PATH = Path(__file__).with_name("strategy.yaml")


def load_params(mode=None, path=PARAMS_PATH):
    """strategy.yaml with a risk mode's overrides applied (risk_modes.yaml). mode=None: the active mode."""
    with open(path) as f:
        return risk_modes.apply(yaml.safe_load(f), mode, "strategy")


def excluded_tickers(mandate, date=None):
    """Tickers the mandate excludes on `date`.

    universe.exclude.tickers entries are either a plain ticker (always excluded) or a mapping
    {ticker, from, until, reason}; dated entries apply only inside their window, so a backtest does not
    remove a stock from the years before the reason existed (e.g. ROKU before its 2026 takeover deal).
    """
    out = {}
    d = pd.Timestamp(date) if date is not None else None
    for e in mandate["universe"]["exclude"]["tickers"]:
        if isinstance(e, str):
            out[e] = "excluded by the mandate"
            continue
        start = pd.Timestamp(e["from"]) if e.get("from") else None
        end = pd.Timestamp(e["until"]) if e.get("until") else None
        if d is None or ((start is None or d >= start) and (end is None or d < end)):
            out[e["ticker"]] = e.get("reason", "excluded by the mandate")
    return out


# ---------------------------------------------------------------- features

def compute_features(close, volume, params, opens=None):
    """Daily panels (dates x tickers) used by ranking. Computed once per run. opens (optional) are only used to
    fill orders at the open (mandate execution.fill_at: open, a round-4 experiment)."""
    s, f = params["signals"], params["filters"]
    rets = close.pct_change(fill_method=None)
    lagged = close.shift(s["skip_days"])
    # Data hygiene: a lookback containing an impossible daily jump means a corrupted price history
    # (a bankruptcy re-listing spliced onto the old stock, e.g. CHRD +25,733% on 2020-11-20, or a
    # botched reverse-split adjustment), which makes the momentum signal garbage.
    data_ok = rets.rolling(f["min_history_days"], min_periods=1).max() <= f.get("max_daily_jump", 3.0)
    extra = {} if opens is None else {"open": opens.reindex(index=close.index, columns=close.columns)}
    if params["selection"].get("weighting") == "size":
        # Company size for size-weighting: a year of average daily dollar volume. The free data has no historical
        # market caps; a full year damps the volume surge that comes with a stock's momentum run.
        extra["size"] = (close * volume).rolling(252, min_periods=126).mean()
    return {
        **extra,
        "data_ok": data_ok,
        "close": close,
        "rets": rets,
        "mom_long": lagged / close.shift(s["long_lookback_days"]) - 1,
        # mid_skip_days (round-3 experiment #6b): skip months t-1 and t-2 in the 6-month leg (Goyal & Wahal 2015)
        "mom_mid": (lagged if s.get("mid_skip_days", s["skip_days"]) == s["skip_days"]
                    else close.shift(s["mid_skip_days"])) / close.shift(s["mid_lookback_days"]) - 1,
        "vol": rets.rolling(s["vol_lookback_days"], min_periods=200).std() * np.sqrt(252),
        "sma": close.rolling(f["sma_days"]).mean(),
        "ret_1m": close / close.shift(21) - 1,
        "dollar_vol": (close * volume).rolling(30, min_periods=20).mean(),
        "history": close.notna().cumsum(),
    }


def _z(x, cap):
    z = (x - x.mean()) / x.std(ddof=0)
    return z.clip(-cap, cap)


def _rows(feat, i, sectors, params, mandate, exclude=(), universe=None):
    """Day i's features for the universe, and which rows pass every entry rule except the 200-day average."""
    u, f = mandate["universe"], params["filters"]
    row = pd.DataFrame({k: feat[k].iloc[i] for k in
                        ("close", "mom_long", "mom_mid", "vol", "sma", "ret_1m", "dollar_vol", "history")})
    row = row.drop(index=[t for t in exclude if t in row.index])
    row = row[row.index.isin(sectors.index)]
    if universe is not None:
        row = row[row.index.isin(list(universe))]
    if "data_ok" in feat:
        row = row[feat["data_ok"].iloc[i].reindex(row.index).fillna(False).astype(bool)]
    ok = (
        row.notna().all(axis=1)
        & (row["history"] >= f["min_history_days"])
        & (row["close"] >= u["min_price_usd"])
        & (row["dollar_vol"] >= u["min_avg_daily_dollar_volume_usd"])
        & (row["ret_1m"] <= f["max_1m_return"])
        & (row["vol"] > 0)
    )
    return row, ok


def _score(r, ref, s):
    """Composite momentum score of rows `r`, z-scored against the rows in `ref` (normally r itself)."""
    w, cap = s["weights"], s["winsorize_z"]

    def z(x, x_ref):
        return ((x - x_ref.mean()) / x_ref.std(ddof=0)).clip(-cap, cap)

    vol_adjusted = s.get("vol_adjusted", False)   # round-3 experiment #6a: both legs per unit of volatility, as MTUM

    def long_mom(d):
        return d["mom_long"] / d["vol"] if vol_adjusted or s.get("risk_adjust_long", True) else d["mom_long"]

    def mid_mom(d):
        return d["mom_mid"] / d["vol"] if vol_adjusted else d["mom_mid"]
    return (w["long_momentum"] * z(long_mom(r), long_mom(ref))
            + w["mid_momentum"] * z(mid_mom(r), mid_mom(ref))
            + w["low_volatility"] * z(-r["vol"], -ref["vol"]))


def rank(feat, i, sectors, params, mandate, exclude=(), universe=None):
    """Rank eligible stocks on day index i. Returns a DataFrame sorted best first.

    universe: optional set of tickers eligible on this day (point-in-time index membership in
    backtests). None = every ticker in `sectors` (the live agent's current list).
    """
    row, ok = _rows(feat, i, sectors, params, mandate, exclude, universe)
    r = row[ok & (row["close"] > row["sma"])].copy()
    if r.empty:
        return r
    r["score"] = _score(r, r, params["signals"])
    r["sector"] = sectors.reindex(r.index)
    r = r.sort_values("score", ascending=False)
    r["rank"] = np.arange(1, len(r) + 1)
    return r


def trend_waived_ranks(feat, i, ranked, tickers, sectors, params, mandate, exclude=(), universe=None):
    """{ticker: rank} for holdings below their 200-day average: the place each would take among today's ranked
    stocks if that one rule were waived for it alone (scored against the ranked names, which keep their ranks).
    Tickers that fail any other eligibility rule are left out. Used by selection.hold_through_trend_breaks."""
    if not tickers or ranked is None or ranked.empty:
        return {}
    row, ok = _rows(feat, i, sectors, params, mandate, exclude, universe)
    cand = row[ok & row.index.isin(list(tickers))]
    if cand.empty:
        return {}
    scores = _score(cand, ranked, params["signals"])
    return {t: int((ranked["score"] > sc).sum()) + 1 for t, sc in scores.items() if pd.notna(sc)}


def risk_on(feat, i, params):
    b = params["regime"]["benchmark"]
    c, m = feat["close"][b].iloc[i], feat["sma"][b].iloc[i]
    return bool(pd.notna(c) and (pd.isna(m) or c > m))      # without a price, nothing says that the market is up


# ---------------------------------------------------------------- state

def new_state(cash):
    return {
        "cash": float(cash),
        "positions": {},         # ticker -> {shares, avg_cost, entry_date, high, last_rank}
        "hwm": float(cash),      # portfolio high-water mark
        "halted": False,         # drawdown hard limit hit; no new buys during cooling-off
        "halted_since": None,
        "loss_sales": {},        # ticker -> date of last sale at a loss (wash-sale guard)
        "last_rebalance": None,
        "realized": {"short_term": 0.0, "long_term": 0.0},
        "costs": {"fees": 0.0, "slippage": 0.0},
    }


def mark_to_market(state, prices):
    """Update per-position highs and the high-water mark. Returns equity."""
    equity = state["cash"]
    for t, p in state["positions"].items():
        px = prices.get(t)
        if pd.notna(px):
            p["high"] = max(p["high"], px)
            p["last_price"] = float(px)
        equity += p["shares"] * p["last_price"]
    state["hwm"] = max(state["hwm"], equity)
    return equity


def weights(state, equity):
    return {t: p["shares"] * p["last_price"] / equity for t, p in state["positions"].items()}


# ---------------------------------------------------------------- decisions

def _invested_cap(state, equity, date, regime_on, mandate):
    """Max invested fraction allowed by the drawdown ladder. Also handles halt/resume."""
    risk = mandate["risk"]
    halt = next(s for s in risk["drawdown_ladder"] if s["action"] == "halt_new_buys")
    drawdown = 1 - equity / state["hwm"]
    if not state["halted"] and drawdown >= risk["max_drawdown_hard"]:
        state["halted"], state["halted_since"] = True, date
    elif state["halted"]:
        waited = (date - state["halted_since"]).days >= halt["resume_after_days"]
        if waited and (regime_on or not halt["resume_requires_risk_on"]):
            state["halted"], state["halted_since"] = False, None
            if halt["reset_high_water_mark"]:
                state["hwm"] = equity
                drawdown = 0.0
    cap = 1.0
    for step in risk["drawdown_ladder"]:
        if drawdown >= step["at"] and "target_invested" in step:
            cap = min(cap, step["target_invested"])
    if state["halted"]:
        cap = min(cap, halt["target_invested"])
    return cap, drawdown


def _bounded_shares(raw, total, lo, hi):
    """Split `total` across names in proportion to `raw`, each kept within [lo, hi] (capped weights are fixed and
    the rest re-split). If even all-at-hi can't absorb `total`, every name gets hi and the remainder stays cash."""
    w, free = {}, dict(raw)
    left = total
    while free:
        s = sum(free.values())
        trial = {k: left * v / s for k, v in free.items()}
        over = {k for k, v in trial.items() if v > hi}
        under = {k for k, v in trial.items() if v < lo}
        if not over and not under:
            w.update(trial)
            break
        for k in over or under:              # fix one side at a time, then re-split what is left
            w[k] = hi if k in over else lo
            left -= w[k]
            free.pop(k)
    return w


def _size_weights(buys, feat, i, after, sectors, pf):
    """Re-weight one rebalance's new buys by momentum score x company size (S&P's style-score transform: 1 + z,
    or 1 / (1 - z) below zero), keeping their total, the position limits and the sector limit."""
    size_now = feat["size"].iloc[i]
    sizes = {o["ticker"]: float(size_now.get(o["ticker"], np.nan)) for o in buys}
    fallback = float(np.nanmedian(list(sizes.values()))) if any(np.isfinite(v) for v in sizes.values()) else 1.0
    raw = {}
    for o in buys:
        z, s = o["score"], sizes[o["ticker"]]
        raw[o["ticker"]] = (1 + z if z >= 0 else 1 / (1 - z)) * (s if np.isfinite(s) and s > 0 else fallback)
    ps = pf["position_size"]
    new = _bounded_shares(raw, sum(o["weight"] for o in buys), ps["min_weight"], ps["max_weight"])
    held_sector = {}
    for t, wt in after.items():
        held_sector[sectors.get(t)] = held_sector.get(sectors.get(t), 0) + wt
    for sec in {sectors.get(o["ticker"]) for o in buys}:
        names = [o["ticker"] for o in buys if sectors.get(o["ticker"]) == sec]
        room = pf["sector"]["max_weight"] - held_sector.get(sec, 0)
        tot = sum(new[t] for t in names)
        if tot > room > 0:                   # the bigger weights broke the sector limit: shrink that sector's buys
            for t in names:
                new[t] *= room / tot
    for o in buys:
        o["weight"] = new[o["ticker"]]


def decide(state, feat, i, sectors, params, mandate, rebalance, candidate_ok=None, universe=None, account=None):
    """Return (orders, context) for day index i.

    orders: list of dicts {ticker, action: sell|trim|buy|sweep, weight, reason, ...}
    candidate_ok: optional callable(ticker) -> (bool, note), e.g. the quality screen.
    universe: optional set of tickers eligible today (see rank()); holdings outside it rank as
    ineligible and are sold at the next rebalance.

    Options that are off unless a mode sets them (round-1 experiments, 2026-10-01):
      risk.stops_need_rank_exit (+ risk.position_backstop_loss): a stop-loss or trailing stop sells only if the
          stock has also left the hold band (rank > hold_rank_max, or unranked); the backstop loss always sells.
      selection.hold_through_trend_breaks: a holding below its 200-day average is ranked as if that rule were
          waived for it (trend_waived_ranks) and sold only on rank.
      portfolio.cash.sweep (+ sweep_band): cash the rules meant to invest sits in this ticker (e.g. SPY) until
          the tranche's next rebalance; the sweep is not a stock position and no stock rule applies to it.
    Round 2 (2026-10-01):
      selection.weighting: size: the stocks picked as usual, weighted by momentum score x company size.
      account: {cap, drawdown, halted} from an account-wide drawdown ladder (risk.ladder_scope: account, set up
          by book_step); it replaces this tranche's own ladder.
    """
    date = feat["close"].index[i]
    prices = feat["close"].iloc[i]
    equity = mark_to_market(state, prices)
    w = weights(state, equity)
    risk, pf, tax = mandate["risk"], mandate["portfolio"], mandate["tax"]
    sel = params["selection"]
    sweep = pf["cash"].get("sweep")
    sweep_w = w.pop(sweep, 0.0) if sweep else 0.0
    stocks = {t: p for t, p in state["positions"].items() if t != sweep}
    regime_on = risk_on(feat, i, params)
    if account is not None:
        cap, drawdown, halted = account["cap"], account["drawdown"], account["halted"]
    else:
        cap, drawdown = _invested_cap(state, equity, date, regime_on, mandate)
        halted = state["halted"]
    ladder_cap = cap
    if rebalance:
        # Cash target and market regime only bite on rebalance days (avoids daily whipsaw).
        cap = min(cap, 1 - pf["cash"]["target"])
        if not regime_on:
            cap = min(cap, params["regime"]["risk_off_invested"])

    orders, selling = [], set()

    def sell(t, reason, **extra):
        orders.append({"ticker": t, "action": "sell", "weight": 0.0, "reason": reason, **extra})
        selling.add(t)

    # 1. Hard exits, checked every run. Never deferred for taxes or the minimum hold.
    excluded = excluded_tickers(mandate, date)
    ranked = None

    def stop_sell(t, p, reason):
        nonlocal ranked
        if risk.get("stops_need_rank_exit"):
            backstop = risk.get("position_backstop_loss")
            if backstop is not None and p["last_price"] <= p["avg_cost"] * (1 - backstop):
                reason += " (backstop)"
            else:
                if ranked is None:
                    ranked = rank(feat, i, sectors, params, mandate, exclude=list(excluded), universe=universe)
                rk = int(ranked.at[t, "rank"]) if t in ranked.index else None
                if rk is not None and rk <= sel["hold_rank_max"]:
                    state["stop_vetoes"] = state.get("stop_vetoes", 0) + 1
                    return                       # the ranking still says hold
                reason += f" and rank {rk if rk is not None else 'none'} > {sel['hold_rank_max']}"
        sell(t, reason)

    for t, p in stocks.items():
        px = p["last_price"]
        if t in excluded:
            sell(t, f"excluded: {excluded[t]}")
        elif px <= p["avg_cost"] * (1 - risk["position_stop_loss"]):
            stop_sell(t, p, f"stop_loss: down {px / p['avg_cost'] - 1:.0%} from cost")
        elif px <= p["high"] * (1 - risk["position_trailing_stop"]):
            stop_sell(t, p, f"trailing_stop: down {px / p['high'] - 1:.0%} from high")

    tol = risk["cap_tolerance"]
    waived = set()
    if rebalance or sum(w.values()) > cap + tol:
        if ranked is None:
            ranked = rank(feat, i, sectors, params, mandate, exclude=list(excluded), universe=universe)
        for t, p in stocks.items():
            if t in ranked.index:
                p["last_rank"] = int(ranked.at[t, "rank"])
            elif rebalance or pd.notna(feat["rets"][t].iloc[i]):     # a lost price doesn't make a stock the worst one
                p["last_rank"] = None
        if sel.get("hold_through_trend_breaks"):
            unranked = [t for t, p in stocks.items() if p["last_rank"] is None and t not in excluded]
            for t, rk in trend_waived_ranks(feat, i, ranked, unranked, sectors, params, mandate,
                                            exclude=list(excluded), universe=universe).items():
                stocks[t]["last_rank"] = rk
                waived.add(t)

    # 2. Soft sells on rebalance days: fell out of the ranking or broke trend.
    if rebalance:
        for t, p in stocks.items():
            if t in selling:
                continue
            held = (date - p["entry_date"]).days
            rk = p["last_rank"]
            if rk is not None and rk <= sel["hold_rank_max"]:
                continue
            reason = "trend_broken: below 200-day average or ineligible" if rk is None \
                else f"rank_decay: rank {rk} > {sel['hold_rank_max']}" + (" (below 200-day average)" if t in waived else "")
            if held < mandate["horizon"]["min_hold_days"]:
                continue
            gain = p["last_price"] > p["avg_cost"]
            to_lt = tax["long_term_days"] - held
            if gain and 0 < to_lt <= tax["defer_window_days"]:
                continue  # let it turn long-term first
            sell(t, reason)

    after = {t: wt for t, wt in w.items() if t not in selling}
    trims = {}
    if rebalance:
        # Trim drifted winners back to max weight.
        for t, wt in after.items():
            if wt > pf["position_size"]["drift_trim_threshold"]:
                trims[t] = (pf["position_size"]["max_weight"], f"drift_trim: weight {wt:.1%}")
                after[t] = pf["position_size"]["max_weight"]

    # 3. Drawdown / regime cap: cut the weakest holdings until under the cap.
    invested = sum(after.values())
    if invested > cap + tol:
        regime_cut = rebalance and not regime_on and cap == params["regime"]["risk_off_invested"]
        why = "regime_risk_off" if regime_cut else "drawdown_ladder"
        weakest = sorted(after, key=lambda t: state["positions"][t]["last_rank"] or 10**6, reverse=True)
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

    # 4. New buys on rebalance days.
    if rebalance and not halted and ranked is not None and not ranked.empty:
        held = list(after)
        room = cap - invested
        # Monthly cap on new names, counted across every rebalance in the month (matters when
        # rebalancing more often than monthly). Refilling up to the minimum position count is exempt.
        month = str(date.to_period("M"))
        opened = state.setdefault("new_positions", {})
        new_allowed = max(risk["max_new_positions_per_month"] - opened.get(month, 0),
                          pf["positions"]["min"] - len(held))
        slots = min(sel["target_positions"] - len(held), new_allowed)
        base_w = (1 - pf["cash"]["target"]) / sel["target_positions"]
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
            note = ""
            if candidate_ok is not None:
                ok, note = candidate_ok(t)
                if not ok:
                    continue
            orders.append({"ticker": t, "action": "buy", "weight": target, "reason": "new_entry",
                           "rank": int(r["rank"]), "score": float(r["score"]), "note": note})
            chosen.append(t)
            sector_w[r["sector"]] = sector_w.get(r["sector"], 0) + target
            room -= target
            slots -= 1
            opened[month] = opened.get(month, 0) + 1
        new_buys = [o for o in orders if o["action"] == "buy"]
        if sel.get("weighting") == "size" and new_buys:
            _size_weights(new_buys, feat, i, after, sectors, pf)

    # 5. Cash sweep: fill the gap between the intended invested level and the stocks with the sweep ticker. The
    # level is set on rebalance days (cash target, regime) and capped daily by the drawdown ladder; none while halted.
    if sweep:
        if rebalance or "sweep_level" not in state:
            state["sweep_level"] = min(1 - pf["cash"]["target"],
                                       1.0 if regime_on else params["regime"]["risk_off_invested"])
        level = 0.0 if halted else min(ladder_cap, state["sweep_level"])
        stocks_after = sum(after.values()) + sum(o["weight"] for o in orders if o["action"] == "buy")
        target = max(0.0, level - stocks_after)
        band = pf["cash"].get("sweep_band", 0.02)
        if (orders and (target > 0 or sweep_w > 0)) or abs(target - sweep_w) > band:
            orders.append({"ticker": sweep, "action": "sweep", "weight": target, "reason": "cash_sweep"})

    context = {"date": date, "equity": equity, "drawdown": drawdown, "invested_cap": cap,
               "risk_on": regime_on, "halted": halted, "ranked": ranked}
    return orders, context


# ---------------------------------------------------------------- tranches
#
# A mode can split its capital into equal tranches (mandate horizon.tranche_days), each rebalancing on its own
# trading day of the month and running every rule on its own slice. With ~9 names a single rebalance day is a
# big source of luck (Focused made 8.4% on day 1 and 11-15% on days 2-10); staggered tranches average it out.
# A one-tranche book on day 1 behaves exactly like the original single portfolio.

def schedule(mandate, day_shift=0):
    """Trading day of the month on which each tranche rebalances (1 = first trading day)."""
    return [d + day_shift for d in mandate["horizon"].get("tranche_days") or [1]]


def month_day(dates):
    """1-based trading-day number within its month, for each date."""
    s = pd.Series(np.arange(len(dates)), index=dates)
    return (s.groupby(dates.to_period("M")).cumcount() + 1).to_numpy()


def new_book(capital, mandate):
    """One portfolio state per tranche, splitting the capital equally."""
    days = schedule(mandate)
    return [new_state(capital / len(days)) for _ in days]


def book_step(book, pending, feat, i, sectors, params, mandate, days, mday, log=None, universe=None,
              force_first=False):
    """One trading day for a book of tranches: fill each tranche's pending orders at today's close, share the
    wash-sale history across tranches (it is an account-level rule), then let every tranche decide; a tranche
    rebalances on its scheduled day. Returns (new pending lists, combined context)."""
    date, prices = feat["close"].index[i], feat["close"].iloc[i]
    fills = prices
    if mandate["execution"].get("fill_at") == "open" and "open" in feat:
        # Round-4 experiment #5: yesterday's orders fill at today's open (missing opens fall back to the close)
        fills = feat["open"].iloc[i].fillna(prices)
    for j, st in enumerate(book):
        if pending[j]:
            n0 = len(log) if log is not None else 0
            execute(st, pending[j], fills, date, mandate, log)
            if log is not None:
                for row in log[n0:]:
                    row["tranche"] = j
    if len(book) > 1:
        losses = {}
        for st in book:
            for t, d in st["loss_sales"].items():
                losses[t] = max(losses.get(t, d), d)
        for st in book:
            st["loss_sales"] = dict(losses)
    account = None
    if mandate["risk"].get("ladder_scope") == "account":
        # One drawdown ladder for the whole account (round-2 experiment): drawdown is measured on the combined
        # equity against the account's own high-water mark, and its cap / halt applies to every tranche.
        acct = book[0].setdefault("account_risk", {"hwm": None, "halted": False, "halted_since": None})
        total = sum(mark_to_market(st, prices) for st in book)
        acct["hwm"] = total if acct["hwm"] is None else max(acct["hwm"], total)
        cap, dd = _invested_cap(acct, total, date, risk_on(feat, i, params), mandate)
        account = {"cap": cap, "drawdown": dd, "halted": acct["halted"]}
    new_pending, ctxs = [], []
    for j, st in enumerate(book):
        rebalance = mday[i] == days[j] or (force_first and j == 0)
        orders, ctx = decide(st, feat, i, sectors, params, mandate, rebalance, universe=universe, account=account)
        new_pending.append(orders)
        ctxs.append(ctx)
    equity = sum(c["equity"] for c in ctxs)
    held = {t for st in book for t in st["positions"]} - {mandate["portfolio"]["cash"].get("sweep")}
    combined = {"date": date, "equity": equity, "invested": 1 - sum(st["cash"] for st in book) / equity,
                "positions": len(held), "risk_on": ctxs[0]["risk_on"], "halted": any(c["halted"] for c in ctxs),
                "ranked": ctxs[0]["ranked"], "tranches": ctxs}
    return new_pending, combined


def merge_book(book):
    """A single state-like view of a book: combined cash, positions (shares summed, cost averaged, earliest
    entry), realized gains and costs. For reports; the tranches keep trading separately."""
    if len(book) == 1:
        return book[0]
    out = {"cash": sum(st["cash"] for st in book), "positions": {},
           "realized": {k: sum(st["realized"][k] for st in book) for k in ("short_term", "long_term")},
           "costs": {k: sum(st.get("costs", {}).get(k, 0.0) for st in book) for k in ("fees", "slippage")}}
    for st in book:
        for t, p in st["positions"].items():
            q = out["positions"].setdefault(t, {"shares": 0.0, "cost": 0.0, "entry_date": p["entry_date"],
                                                 "high": p["high"], "last_price": p["last_price"]})
            q["shares"] += p["shares"]
            q["cost"] += p["shares"] * p["avg_cost"]
            q["entry_date"] = min(q["entry_date"], p["entry_date"])
    for q in out["positions"].values():
        q["avg_cost"] = q.pop("cost") / q["shares"] if q["shares"] else 0.0
    return out


# ---------------------------------------------------------------- execution

def execute(state, orders, prices, date, mandate, log=None):
    """Fill orders at `prices`. Sells first, then buys from available cash.

    Every fill pays slippage (worse price) AND an exchange fee (% of notional, from cash).
    Fees are included in the cost basis / netted from proceeds for realized P&L.
    A cash-sweep order (action "sweep", weight = target weight of the sweep ticker) becomes a trim/sell placed
    before the buys (to fund them) or a top-up ("add") after them.
    """
    slip = mandate["costs"]["assumed_slippage_bps"] / 10_000
    fee = mandate["costs"].get("exchange_fee_bps", 0) / 10_000
    lt_days = mandate["tax"]["long_term_days"]
    costs = state.setdefault("costs", {"fees": 0.0, "slippage": 0.0})
    equity = mark_to_market(state, prices)
    if any(o["action"] == "sweep" for o in orders):
        orders = [x for o in orders for x in _sweep_fill(state, o, prices, equity)]
    order_rank = {"sell": 0, "trim": 1, "buy": 2, "add": 3}
    for o in sorted(orders, key=lambda o: order_rank[o["action"]]):
        t, px = o["ticker"], prices.get(o["ticker"])
        if pd.isna(px):
            continue
        pos = state["positions"].get(t)
        if o["action"] in ("sell", "trim") and pos:
            target_shares = 0.0 if o["action"] == "sell" else o["weight"] * equity / px
            qty = pos["shares"] - target_shares
            if qty <= 0:
                continue
            fill = px * (1 - slip)
            gross = qty * fill
            fee_paid = gross * fee
            pnl = gross - fee_paid - qty * pos["avg_cost"]
            term = "long_term" if (date - pos["entry_date"]).days >= lt_days else "short_term"
            state["realized"][term] += pnl
            state["cash"] += gross - fee_paid
            costs["fees"] += fee_paid
            costs["slippage"] += qty * (px - fill)
            pos["shares"] -= qty
            if pnl < 0:
                state["loss_sales"][t] = date
            if pos["shares"] <= 1e-9:
                del state["positions"][t]
            _log(log, date, t, o, -qty, px, fill, fee_paid, pnl, term)
        elif o["action"] == "buy":
            fill = px * (1 + slip)
            spend = min(o["weight"] * equity, state["cash"])
            if spend <= 0:
                continue
            fee_paid = spend * fee / (1 + fee)
            qty = (spend - fee_paid) / fill
            state["cash"] -= spend
            costs["fees"] += fee_paid
            costs["slippage"] += qty * (fill - px)
            state["positions"][t] = {"shares": qty, "avg_cost": spend / qty, "entry_date": date,
                                     "high": float(px), "last_price": float(px),
                                     "last_rank": o.get("rank")}
            _log(log, date, t, o, qty, px, fill, fee_paid, 0.0, "")
        elif o["action"] == "add":            # top up a holding (the cash sweep); cost basis averaged
            fill = px * (1 + slip)
            spend = min(o["amount"], state["cash"])
            if spend <= 0:
                continue
            fee_paid = spend * fee / (1 + fee)
            qty = (spend - fee_paid) / fill
            state["cash"] -= spend
            costs["fees"] += fee_paid
            costs["slippage"] += qty * (fill - px)
            if pos:
                pos["avg_cost"] = (pos["avg_cost"] * pos["shares"] + spend) / (pos["shares"] + qty)
                pos["shares"] += qty
            else:
                state["positions"][t] = {"shares": qty, "avg_cost": spend / qty, "entry_date": date,
                                         "high": float(px), "last_price": float(px), "last_rank": None}
            _log(log, date, t, o, qty, px, fill, fee_paid, 0.0, "")
    return mark_to_market(state, prices)


def _sweep_fill(state, o, prices, equity):
    """Translate one order: a sweep becomes a trim/sell (if over its target) or an add (if under); others pass."""
    if o["action"] != "sweep":
        return [o]
    px = prices.get(o["ticker"])
    if pd.isna(px):
        return []
    pos = state["positions"].get(o["ticker"])
    have, want = (pos["shares"] * px if pos else 0.0), o["weight"] * equity
    if want < have - 0.01:
        return [{**o, "action": "trim" if want > 0.01 else "sell"}]
    if want > have + 0.01:
        return [{**o, "action": "add", "amount": want - have}]
    return []


def _log(log, date, t, o, qty, px, fill, fee_paid, pnl, term):
    if log is not None:
        log.append({"date": date, "ticker": t, "action": o["action"], "shares": qty,
                    "close": px, "fill_price": fill, "value": qty * fill, "exchange_fee": fee_paid,
                    "slippage": abs(qty) * abs(fill - px), "realized_pnl": pnl, "term": term,
                    "reason": o["reason"]})
