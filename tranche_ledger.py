"""Per-tranche share and cash ledger, so a tranched mode can trade on ONE broker account.

The broker only knows the account total per ticker. Each tranche's shares and cash live here:
  - decide() runs per tranche on that tranche's slice of the ledger;
  - opposite orders on the same ticker are crossed internally at the signal close (no broker trade);
  - the remaining net order per ticker goes to the broker, with a record of which tranches asked for it;
  - at the next run each fill is allocated back to those tranches in proportion to what they asked for;
  - finally the ledger is reconciled to the broker's actual positions and cash (rounding, dividends,
    corporate actions, manual changes): tranche shares are scaled per ticker, and the cash difference
    is spread by tranche equity.
A one-portfolio state (the original format) is split into equal tranches the first time a tranched mode runs,
and tranches are merged back if the account returns to a one-tranche mode.
"""
import copy
import json
import math

import pandas as pd

from strategy import new_state

EPS = 1e-9
DUST_USD = 0.01   # a position worth less than a cent is closed out (broker quantities are rounded to 6 decimals)


# ---------------------------------------------------------------- state format

def _ts(v):
    return pd.Timestamp(v) if v else None


def load(path):
    """Raw state file -> dict with Timestamps restored. Returns None when there is no state yet."""
    if not path.exists():
        return None
    raw = json.loads(path.read_text())
    tranches = raw["tranches"] if raw.get("format") == "tranches" else [raw]
    for st in tranches:
        for p in st.get("positions", {}).values():
            p["entry_date"] = _ts(p.get("entry_date"))
        st["loss_sales"] = {k: _ts(v) for k, v in st.get("loss_sales", {}).items()}
        for k in ("halted_since", "last_rebalance", "last_run"):
            st[k] = _ts(st.get(k))
    if raw.get("format") == "tranches":
        raw["last_run"] = _ts(raw.get("last_run"))
        return raw
    return raw  # one-portfolio state, as written by paper.save_state


def save(book, path):
    def enc(o):
        if isinstance(o, pd.Timestamp):
            return o.isoformat()
        raise TypeError(type(o))
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(book, default=enc, indent=2))


def split(single, n, days, mode):
    """One-portfolio state -> a tranche book: every position, the cash and the high-water mark divided equally.
    Positions keep their cost, entry date and high, so stops, holding periods and taxes carry over."""
    tranches = []
    for _ in range(n):
        st = new_state(single.get("cash", 0.0) / n)
        st.update({
            "positions": {t: {**copy.deepcopy(p), "shares": p["shares"] / n} for t, p in single.get("positions", {}).items()
                          if p.get("shares", 0) > EPS},
            "hwm": single.get("hwm", 0.0) / n,
            "loss_sales": dict(single.get("loss_sales", {})),
            "realized": {k: v / n for k, v in single.get("realized", {"short_term": 0, "long_term": 0}).items()},
            "costs": {k: v / n for k, v in single.get("costs", {"fees": 0, "slippage": 0}).items()},
            "new_positions": dict(single.get("new_positions", {})),
            "last_rebalance": None,   # each tranche rebalances on its own next scheduled day
            "transition": True,       # ...and on that day switches its inherited holdings to the new mode
        })
        tranches.append(st)
    return {"format": "tranches", "mode": mode, "tranche_days": list(days), "last_run": single.get("last_run"),
            "tranches": tranches, "open_orders": [], "migrated_from_single": True}


def merge(book):
    """A tranche book -> one-portfolio state (shares summed, cost averaged, earliest entry, highest high)."""
    out = new_state(sum(st["cash"] for st in book["tranches"]))
    out.update(hwm=sum(st["hwm"] for st in book["tranches"]), last_run=book.get("last_run"), pending=[],
               last_rebalance=max((st["last_rebalance"] for st in book["tranches"] if st.get("last_rebalance")), default=None))
    for st in book["tranches"]:
        for k in ("short_term", "long_term"):
            out["realized"][k] += st["realized"][k]
        for k in ("fees", "slippage"):
            out["costs"][k] += st.get("costs", {}).get(k, 0.0)
        for t, d in st["loss_sales"].items():
            out["loss_sales"][t] = max(out["loss_sales"].get(t, d), d)
        for t, p in st["positions"].items():
            q = out["positions"].setdefault(t, {**copy.deepcopy(p), "shares": 0.0, "_cost": 0.0})
            q["_cost"] += p["shares"] * p["avg_cost"]
            q["shares"] += p["shares"]
            q["entry_date"] = min(q["entry_date"], p["entry_date"]) if q.get("entry_date") else p["entry_date"]
            q["high"] = max(q["high"], p["high"])
    for q in out["positions"].values():
        q["avg_cost"] = q.pop("_cost") / q["shares"] if q["shares"] > EPS else q["avg_cost"]
    return out


def held_tickers(book):
    return sorted({t for st in book["tranches"] for t, p in st["positions"].items() if p["shares"] > EPS})


# ---------------------------------------------------------------- fills and reconciliation

def _buy(st, t, qty, px, date, rank=None):
    p = st["positions"].get(t)
    if p is None or p["shares"] <= EPS:
        st["positions"][t] = {"shares": qty, "avg_cost": px, "entry_date": date, "high": px, "last_price": px,
                              "last_rank": rank}
    else:
        p["avg_cost"] = (p["avg_cost"] * p["shares"] + px * qty) / (p["shares"] + qty)
        p["shares"] += qty
        p["high"] = max(p["high"], px)
    st["cash"] -= qty * px


def _sell(st, t, qty, px, date, lt_days):
    p = st["positions"].get(t)
    if p is None:
        return 0.0
    qty = min(qty, p["shares"])
    pnl = qty * (px - p["avg_cost"])
    term = "long_term" if (date - p["entry_date"]).days >= lt_days else "short_term"
    st["realized"][term] += pnl
    st["cash"] += qty * px
    p["shares"] -= qty
    if pnl < 0:
        st["loss_sales"][t] = date
    if p["shares"] * px < DUST_USD:
        st["cash"] += max(p["shares"], 0.0) * px
        del st["positions"][t]
    return pnl


def allocate_fills(book, closed_orders, session_of, lt_days, today=None):
    """Allocate broker fills to the tranches that asked for them. Matching is by client order id, and each
    open-order record is used once, so re-seeing an old fill changes nothing. Returns notes for the report."""
    notes, by_id = [], {o["client_order_id"]: o for o in closed_orders if o.get("client_order_id")}
    still_open = []
    for rec in book.get("open_orders", []):
        o = by_id.get(rec["cid"])
        if o is None:
            if today is not None and (pd.Timestamp(today) - pd.Timestamp(rec["date"])).days > 7:
                notes.append(f"{rec['side']} {rec['ticker']} from {rec['date']} never reported as closed; dropped "
                             "(the reconciliation to broker positions covers any fill)")
            else:
                still_open.append(rec)    # not closed yet (or not reported): keep for the next run
            continue
        qty, px = float(o.get("filled_qty") or 0), o.get("filled_avg_price")
        if qty <= EPS or not px:
            notes.append(f"{rec['side']} {rec['ticker']} not filled ({o.get('status')}); the tranches will re-decide")
            continue
        date = session_of(o)
        total = sum(a["amount"] for a in rec["allocations"])
        for a in rec["allocations"]:
            q = qty * a["amount"] / total
            st = book["tranches"][a["tranche"]]
            if rec["side"] == "buy":
                _buy(st, rec["ticker"], q, px, date, a.get("rank"))
            else:
                _sell(st, rec["ticker"], q, px, date, lt_days)
    book["open_orders"] = still_open
    return notes


def reconcile(book, broker_positions, broker_cash, tol=0.01):
    """Make the ledger agree with the broker. Per ticker, tranche shares are scaled to the broker's quantity;
    a ticker the ledger holds but the broker doesn't is written off at its last price; the cash difference
    (dividends, interest, rounding) is spread by tranche equity. Returns notes for anything beyond `tol`."""
    notes = []
    tranches = book["tranches"]
    for t in held_tickers(book):
        ledger = sum(st["positions"][t]["shares"] for st in tranches if t in st["positions"])
        actual = broker_positions.get(t, {}).get("qty", 0.0)
        if actual <= EPS:
            notes.append(f"{t}: the ledger held {ledger:.4f} shares but the broker holds none; removed from the tranches")
            for st in tranches:
                p = st["positions"].pop(t, None)
                if p:
                    st["cash"] += p["shares"] * p.get("last_price", p["avg_cost"])
            continue
        if abs(actual - ledger) > tol * ledger:
            notes.append(f"{t}: ledger {ledger:.4f} vs broker {actual:.4f} shares; scaled to the broker")
        scale = actual / ledger
        for st in tranches:
            if t in st["positions"]:
                p = st["positions"][t]
                p["shares"] *= scale
                px = broker_positions[t].get("current_price") or p.get("last_price", p["avg_cost"])
                if p["shares"] * px < DUST_USD:      # rounding dust left by a full sale
                    st["cash"] += p["shares"] * px
                    del st["positions"][t]
    ledger_cash = sum(st["cash"] for st in tranches)
    diff = broker_cash - ledger_cash
    if abs(diff) > 0.005:
        prices = {t: p.get("current_price") for t, p in broker_positions.items()}
        eq = [st["cash"] + sum(p["shares"] * (prices.get(t) or p.get("last_price", p["avg_cost"]))
                               for t, p in st["positions"].items()) for st in tranches]
        total = sum(eq) or 1.0
        for st, e in zip(tranches, eq):
            st["cash"] += diff * e / total
        if abs(diff) > tol * total:
            notes.append(f"cash: ledger ${ledger_cash:,.2f} vs broker ${broker_cash:,.2f}; difference spread by equity")
    return notes


# ---------------------------------------------------------------- order planning

def plan(tranche_orders, tranche_states, ref_prices, tranche_equity):
    """Turn each tranche's decide() orders into internal crosses plus net broker orders.

    tranche_orders[j]: orders from decide() for tranche j; tranche_states[j]: its decide state (shares, cash);
    ref_prices: signal-close price per ticker; tranche_equity[j]: its equity at the signal close.
    Sells come first; a tranche's buys are funded by its cash plus its own expected sale proceeds (no margin).
    Returns (crosses, broker_orders). Amounts in a broker order's allocations are shares for sells and dollars
    for buys; each allocation also carries the decide() order it came from.
    """
    sells, buys = {}, {}
    rank = {"sell": 0, "trim": 1, "buy": 2}
    for j, orders in enumerate(tranche_orders):
        st, eq = tranche_states[j], tranche_equity[j]
        cash = st["cash"]
        for o in sorted(orders, key=lambda o: rank[o["action"]]):
            t, px = o["ticker"], ref_prices[o["ticker"]]
            if o["action"] in ("sell", "trim"):
                held = st["positions"].get(t, {}).get("shares", 0.0)
                qty = held if o["action"] == "sell" else math.floor((held - o["weight"] * eq / px) * 1e6) / 1e6
                if qty > EPS:
                    sells.setdefault(t, []).append({"tranche": j, "qty": min(qty, held), "order": o})
                    cash += min(qty, held) * px
            else:
                notional = min(o["weight"] * eq, cash * 0.995)   # buffer for the open gap
                if notional >= 1:
                    buys.setdefault(t, []).append({"tranche": j, "notional": notional, "order": o})
                    cash -= notional
    crosses, broker_orders = [], []
    for t in sorted(set(sells) | set(buys)):
        px = ref_prices[t]
        s_list, b_list = sells.get(t, []), buys.get(t, [])
        s_qty = sum(s["qty"] for s in s_list)
        b_qty = sum(b["notional"] / px for b in b_list)
        x = min(s_qty, b_qty)
        if x > EPS:
            crosses.append({"ticker": t, "qty": x, "price": px,
                            "sellers": [{"tranche": s["tranche"], "qty": x * s["qty"] / s_qty, "order": s["order"]} for s in s_list],
                            "buyers": [{"tranche": b["tranche"], "qty": x * (b["notional"] / px) / b_qty, "order": b["order"]}
                                       for b in b_list]})
        if s_qty - x > EPS:
            left = (s_qty - x) / s_qty
            broker_orders.append({"ticker": t, "side": "sell", "qty": s_qty - x, "ref_price": px,
                                  "allocations": [{"tranche": s["tranche"], "amount": s["qty"] * left, "order": s["order"]}
                                                  for s in s_list]})
        elif b_qty - x > EPS:
            left = (b_qty - x) / b_qty
            broker_orders.append({"ticker": t, "side": "buy", "notional": (b_qty - x) * px, "ref_price": px,
                                  "allocations": [{"tranche": b["tranche"], "amount": b["notional"] * left,
                                                   "rank": b["order"].get("rank"), "order": b["order"]} for b in b_list]})
    return crosses, broker_orders


def apply_crosses(book, crosses, date, lt_days):
    """Book internal crosses at the signal close: sellers get cash, buyers get shares."""
    for c in crosses:
        for s in c["sellers"]:
            _sell(book["tranches"][s["tranche"]], c["ticker"], s["qty"], c["price"], date, lt_days)
        for b in c["buyers"]:
            _buy(book["tranches"][b["tranche"]], c["ticker"], b["qty"], c["price"], date, b["order"].get("rank"))


def transition_orders(st, target_orders, prices, equity, min_trade=0.005):
    """Orders that switch a tranche's inherited holdings to the portfolio a fresh tranche of the new mode would
    build today (target_orders = decide() buys on an empty tranche): held names in the target are resized to
    their target weight, other holdings are sold, and new target names are bought. Changes smaller than
    min_trade of equity are skipped."""
    target = {o["ticker"]: o for o in target_orders if o["action"] == "buy"}
    out = []
    for t, p in st["positions"].items():
        value = p["shares"] * prices.get(t, p.get("last_price", p["avg_cost"]))
        w_now = value / equity
        if t not in target:
            out.append({"ticker": t, "action": "sell", "weight": 0.0, "reason": "mode_switch: not in the new portfolio"})
        elif w_now > target[t]["weight"] + min_trade:
            out.append({"ticker": t, "action": "trim", "weight": target[t]["weight"],
                        "reason": f"mode_switch: resize {w_now:.1%} -> {target[t]['weight']:.1%}"})
        elif w_now < target[t]["weight"] - min_trade:
            out.append({**target[t], "weight": target[t]["weight"] - w_now,
                        "reason": f"mode_switch: resize {w_now:.1%} -> {target[t]['weight']:.1%}"})
    for t, o in target.items():
        if t not in st["positions"]:
            out.append({**o, "reason": "mode_switch: new position"})
    return out


def due(st, day, mday_today, date, override_daily):
    """A tranche rebalances once a month, on or after its scheduled trading day (so a skipped run catches up),
    or every day while the mandate's temporary daily override is active."""
    if override_daily:
        return True
    last = st.get("last_rebalance")
    return mday_today >= day and (last is None or last.to_period("M") != date.to_period("M"))
