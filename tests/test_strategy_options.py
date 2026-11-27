"""Unit tests for the round-1 strategy options (off unless a mode sets them), on synthetic prices.

  risk.stops_need_rank_exit / position_backstop_loss   (#2a)
  selection.hold_through_trend_breaks                  (#2b)
  portfolio.cash.sweep                                 (#3)
  universe.indices via data.pit_eligible               (#1)
  experiments in risk_modes.yaml can't be the active mode

Run from the project folder:  .venv/bin/python tests/test_strategy_options.py
"""
import copy
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modes  # noqa: E402
from data import pit_eligible  # noqa: E402
from mandate import load_mandate  # noqa: E402
from strategy import (book_step, compute_features, decide, execute, load_params, new_state, rank,  # noqa: E402
                      trend_waived_ranks)

fails = 0


def expect(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name)


# ---------------------------------------------------------------- synthetic market
rng = np.random.default_rng(7)
dates = pd.bdate_range("2024-01-01", periods=420)
t = np.arange(len(dates)) / 252
px = {f"S{k:02d}": 100 * np.exp((0.9 - 0.04 * k) * t + np.cumsum(rng.normal(0, 0.01, len(t)))) for k in range(1, 31)}
dip = 100 * np.exp(1.0 * t)                      # strong for 380 days, then -45% in the last 40: below its 200-day average
dip[380:] = dip[379] * np.linspace(1, 0.55, 40)
px["DIP"] = dip * np.exp(np.cumsum(rng.normal(0, 0.005, len(t))))
px["SPY"] = 400 * np.exp(0.12 * t)
close = pd.DataFrame(px, index=dates)
volume = pd.DataFrame(1e6, index=dates, columns=close.columns)
names = [c for c in close.columns if c != "SPY"]
sectors = pd.Series({c: ["Tech", "Health", "Energy", "Industrials", "Financials"][k % 5] for k, c in enumerate(names)})

P0, M0 = load_params("focused_t4"), load_mandate("focused_t4")
feat = compute_features(close, volume, P0)
i = len(dates) - 1
D = dates[i]
last = close.iloc[i]
ranked = rank(feat, i, sectors, P0, M0)
expect("synthetic setup: DIP is below its 200-day average, so it is unranked", "DIP" not in ranked.index)
expect("synthetic setup: S01 ranks near the top", ranked.loc["S01", "rank"] <= 3)


def pos(ticker, weight, cost_ratio=1.0, high_ratio=1.0, equity=100_000.0):
    p = float(last[ticker])
    return {"shares": weight * equity / p, "avg_cost": p / cost_ratio, "entry_date": D - pd.Timedelta(days=200),
            "high": p / high_ratio, "last_price": p, "last_rank": 1}


def state_with(positions, equity=100_000.0):
    st = new_state(equity)
    st["positions"] = {k: pos(k, *v, equity=equity) for k, v in positions.items()}
    st["cash"] = equity - sum(p["shares"] * p["last_price"] for p in st["positions"].values())
    st["hwm"] = equity
    return st


def sells(orders):
    return {o["ticker"]: o["reason"] for o in orders if o["action"] == "sell"}


# ---------------------------------------------------------------- #2a stops need the ranking to agree
M_stop = copy.deepcopy(M0)
M_stop["risk"].update(stops_need_rank_exit=True, position_backstop_loss=0.35)
P_band = copy.deepcopy(P0)
P_band["selection"]["hold_rank_max"] = 10
weak = ranked.index[-1]                          # the lowest-ranked stock (rank > 10)
held = {"S01": (0.1, 0.78), "S02": (0.1, 0.60), weak: (0.1, 0.78)}   # (weight, price / cost)
o_off = sells(decide(state_with(held), feat, i, sectors, P_band, M0, rebalance=False)[0])
expect("stops off: all three -20% stops sell", set(o_off) == {"S01", "S02", weak}
       and all(r.startswith("stop_loss") for r in o_off.values()))
st = state_with(held)
o_on = sells(decide(st, feat, i, sectors, P_band, M_stop, rebalance=False)[0])
expect("stops need rank: a stock still in the hold band is kept", "S01" not in o_on and st.get("stop_vetoes") == 1)
expect("stops need rank: a -40% loss hits the -35% backstop and sells", "(backstop)" in o_on.get("S02", ""))
expect("stops need rank: a stock past the hold band sells, with its rank in the reason",
       f"rank {int(ranked.loc[weak, 'rank'])} > 10" in o_on.get(weak, ""))
trail = {"S01": (0.1, 1.0, 0.70)}                # trailing stop: -30% from the high, at cost
expect("stops need rank: the trailing stop is vetoed the same way",
       "S01" not in sells(decide(state_with(trail), feat, i, sectors, P_band, M_stop, rebalance=False)[0])
       and "S01" in sells(decide(state_with(trail), feat, i, sectors, P_band, M0, rebalance=False)[0]))

# ---------------------------------------------------------------- #2b no sale on a 200-day break alone
P_trend = copy.deepcopy(P0)
P_trend["selection"]["hold_through_trend_breaks"] = True
waived = trend_waived_ranks(feat, i, ranked, ["DIP"], sectors, P0, M0)
expect("trend waiver: DIP gets a rank among today's ranked stocks", "DIP" in waived and 1 <= waived["DIP"] <= len(ranked) + 1)
o_base = sells(decide(state_with({"DIP": (0.1,)}), feat, i, sectors, P0, M0, rebalance=True)[0])
expect("trend rule on: DIP is sold for breaking its 200-day average", o_base.get("DIP", "").startswith("trend_broken"))
o_keep = sells(decide(state_with({"DIP": (0.1,)}), feat, i, sectors, P_trend, M0, rebalance=True)[0])
expect("trend waiver: DIP is kept while its waived rank is inside the hold band (38)", "DIP" not in o_keep)
P_tight = copy.deepcopy(P_trend)
P_tight["selection"]["hold_rank_max"] = waived["DIP"] - 1
o_sold = sells(decide(state_with({"DIP": (0.1,)}), feat, i, sectors, P_tight, M0, rebalance=True)[0])
expect("trend waiver: DIP is sold on rank once its waived rank is past the band",
       o_sold.get("DIP", "").startswith("rank_decay") and "below 200-day average" in o_sold["DIP"])
no_universe = sells(decide(state_with({"DIP": (0.1,)}), feat, i, sectors, P_trend, M0, rebalance=True,
                           universe=set(names) - {"DIP"})[0])
expect("trend waiver: a holding outside the universe is still sold as ineligible",
       no_universe.get("DIP", "").startswith("trend_broken"))

# ---------------------------------------------------------------- #3 cash sweep
M_sweep = copy.deepcopy(M0)
M_sweep["portfolio"]["cash"].update(sweep="SPY", sweep_band=0.02)
five = {k: (0.1,) for k in ["S03", "S04", "S05", "S06", "S07"]}
st = state_with(five)
orders, _ = decide(st, feat, i, sectors, P0, M_sweep, rebalance=False)
sw = [o for o in orders if o["action"] == "sweep"]
expect("sweep: 50% in stocks on a quiet day -> SPY target 45% (95% level)", len(sw) == 1 and abs(sw[0]["weight"] - 0.45) < 1e-9)
eq = execute(st, orders, last, D, M_sweep)
spy_w = st["positions"]["SPY"]["shares"] * last["SPY"] / eq
expect("sweep: the fill parks ~45% in SPY and leaves ~5% cash", abs(spy_w - 0.45) < 0.002 and abs(st["cash"] / eq - 0.05) < 0.002)
orders, _ = decide(st, feat, i, sectors, P0, M_sweep, rebalance=True)
buys = [o for o in orders if o["action"] == "buy"]
sw = [o for o in orders if o["action"] == "sweep"]
expect("sweep: a rebalance buys stocks and shrinks the SPY target", len(buys) == 4 and sw and sw[0]["weight"] < 0.1)
eq = execute(st, orders, last, D, M_sweep)
got = [st["positions"][o["ticker"]]["shares"] * last[o["ticker"]] / eq for o in buys]
expect("sweep: SPY is sold before the buys, so every buy gets its full size",
       all(abs(g - o["weight"]) < 0.003 for g, o in zip(got, buys)))
st["positions"]["SPY"]["avg_cost"] = last["SPY"] / 0.6      # SPY 40% under water: no stop applies to the sweep
expect("sweep: no stop-loss or other stock rule touches SPY",
       "SPY" not in sells(decide(st, feat, i, sectors, P0, M_sweep, rebalance=True)[0]))
st["halted"], st["halted_since"] = True, D
orders, _ = decide(st, feat, i, sectors, P0, M_sweep, rebalance=False)
execute(st, orders, last, D, M_sweep)
expect("sweep: halted by the drawdown ladder -> SPY sold", "SPY" not in st["positions"])
st2 = state_with(five)
st2["positions"]["SPY"] = pos("SPY", 0.3)
st2["cash"] -= st2["positions"]["SPY"]["shares"] * last["SPY"]
_, ctx = book_step([st2], [[]], feat, i, sectors, P0, M_sweep, [1], np.ones(len(dates), dtype=int) * 2)
expect("sweep: the position count leaves SPY out", ctx["positions"] == 5)
o_plain, _ = decide(state_with(five), feat, i, sectors, P0, M0, rebalance=False)
expect("sweep off: no sweep orders", not any(o["action"] == "sweep" for o in o_plain))


# ---------------------------------------------------------------- #1 S&P 500 only
class Fake:
    def __init__(self, s):
        self.s = frozenset(s)

    def members_on(self, d):
        return self.s


combined, by = Fake({"A", "B", "C", "D"}), {"sp500": Fake({"A", "B", "X"}), "sp400": Fake({"C", "D"})}
expect("indices default: the combined membership function itself",
       pit_eligible(combined, {"universe": {}}, by) == combined.members_on
       and pit_eligible(combined, {"universe": {"indices": ["sp500", "sp400"]}}, by) == combined.members_on)
expect("indices [sp500]: S&P 500 names that are in the combined history",
       pit_eligible(combined, {"universe": {"indices": ["sp500"]}}, by)(D) == {"A", "B"})
try:
    pit_eligible(combined, {"universe": {"indices": ["nasdaq"]}}, by)
    expect("indices: an unknown index is refused", False)
except ValueError:
    expect("indices: an unknown index is refused", True)

# ---------------------------------------------------------------- #4 size-weighted positions
from strategy import _bounded_shares  # noqa: E402

w = _bounded_shares({"A": 100.0, "B": 10.0, "C": 1.0}, 0.30, 0.04, 0.16)
expect("bounded shares: keeps the total, the caps, and the size order",
       abs(sum(w.values()) - 0.30) < 1e-12 and max(w.values()) <= 0.16 + 1e-12 and min(w.values()) >= 0.04 - 1e-12
       and w["A"] >= w["B"] >= w["C"])
w = _bounded_shares({"A": 1.0}, 0.30, 0.04, 0.16)
expect("bounded shares: one name can't take more than the cap (the rest stays cash)", w == {"A": 0.16})
P_size = copy.deepcopy(P0)
P_size["selection"]["weighting"] = "size"
vol_size = volume.copy()
vol_size["S05"] = 50e6                          # S05 trades 50x more dollars than the others: the 'big company'
feat_size = compute_features(close, vol_size, P_size)
o_eq = [o for o in decide(state_with({}), feat_size, i, sectors, P0, M0, rebalance=True)[0] if o["action"] == "buy"]
o_sz = [o for o in decide(state_with({}), feat_size, i, sectors, P_size, M0, rebalance=True)[0] if o["action"] == "buy"]
expect("size weighting: the same stocks as equal weighting", [o["ticker"] for o in o_eq] == [o["ticker"] for o in o_sz])
expect("size weighting: same total, within 4-16%, biggest company gets the most",
       abs(sum(o["weight"] for o in o_eq) - sum(o["weight"] for o in o_sz)) < 1e-9
       and all(0.04 - 1e-9 <= o["weight"] <= 0.16 + 1e-9 for o in o_sz)
       and ("S05" not in {o["ticker"] for o in o_sz} or max(o_sz, key=lambda o: o["weight"])["ticker"] == "S05"))
expect("size weighting off: the size feature isn't even computed", "size" not in feat)

# ---------------------------------------------------------------- #9 one account-wide ladder
M_acct = copy.deepcopy(M0)
M_acct["risk"]["ladder_scope"] = "account"
M_acct["risk"]["drawdown_ladder"][-1]["target_invested"] = 0.0
t1, t2 = state_with({"S03": (0.3,), "S04": (0.3,)}), state_with({"S05": (0.3,), "S06": (0.3,)})
total = 200_000.0
t1["account_risk"] = {"hwm": total / 0.69, "halted": False, "halted_since": None}   # account down 31% from its high
pending, ctx = book_step([t1, t2], [[], []], feat, i, sectors, P0, M_acct, [1, 6], np.ones(len(dates), dtype=int) * 3)
expect("account ladder: a -31% account drawdown halts the account (the tranches' own ladders are bypassed)",
       t1["account_risk"]["halted"] and not t1["halted"] and not t2["halted"] and ctx["halted"])
expect("account ladder: every tranche moves to cash on the halt",
       all({o["ticker"] for o in p if o["action"] == "sell" and o["reason"].startswith("drawdown_ladder")} == set(st["positions"])
           for p, st in zip(pending, [t1, t2])))
t1b, t2b = state_with({"S03": (0.3,), "S04": (0.3,)}), state_with({"S05": (0.3,), "S06": (0.3,)})
pending, ctx = book_step([t1b, t2b], [[], []], feat, i, sectors, P0, M0, [1, 6], np.ones(len(dates), dtype=int) * 3)
expect("tranche ladders (default): no drawdown in either tranche, so no sales", not any(pending) and not ctx["halted"])

# ---------------------------------------------------------------- #6 signal settings (round 3)
from strategy import _score  # noqa: E402

P_skip = copy.deepcopy(P0)
P_skip["signals"]["mid_skip_days"] = 42
f_skip = compute_features(close, volume, P_skip)
expect("skip-2: the 6-month leg runs from t-126 to t-42 days", np.allclose(
    f_skip["mom_mid"].iloc[i], (close.shift(42) / close.shift(126) - 1).iloc[i], equal_nan=True)
    and np.allclose(f_skip["mom_long"].iloc[i], feat["mom_long"].iloc[i], equal_nan=True))
P_vol = copy.deepcopy(P0)
P_vol["signals"]["vol_adjusted"] = True
P_vol["signals"]["risk_adjust_long"] = False           # the setting must win over the walk-forward's per-mix switch
r = ranked[["mom_long", "mom_mid", "vol"]]
zs = lambda x: ((x - x.mean()) / x.std(ddof=0)).clip(-3, 3)  # noqa: E731
manual = 0.6 * zs(r["mom_long"] / r["vol"]) + 0.4 * zs(r["mom_mid"] / r["vol"])
expect("volatility-adjusted score: both legs divided by volatility, whatever risk_adjust_long says",
       np.allclose(_score(r, r, P_vol["signals"]), manual))

# ---------------------------------------------------------------- #5 fill at the open (round 4)
M_open = copy.deepcopy(M0)
M_open["execution"]["fill_at"] = "open"
feat_open = compute_features(close, volume, P0, opens=close * 1.02)
buy = [{"ticker": "S03", "action": "buy", "weight": 0.10, "reason": "new_entry", "rank": 3}]
st_o, st_c = new_state(100_000.0), new_state(100_000.0)
book_step([st_o], [list(buy)], feat_open, i, sectors, P0, M_open, [99], np.ones(len(dates), dtype=int))
book_step([st_c], [list(buy)], feat_open, i, sectors, P0, M0, [99], np.ones(len(dates), dtype=int))
slip, fee = M0["costs"]["assumed_slippage_bps"] / 1e4, M0["costs"]["exchange_fee_bps"] / 1e4
expect("open fills: yesterday's order fills at today's open (plus slippage)",
       abs(st_o["positions"]["S03"]["avg_cost"] / (last["S03"] * 1.02 * (1 + slip)) - 1 - fee) < 1e-3
       and abs(st_c["positions"]["S03"]["avg_cost"] / (last["S03"] * (1 + slip)) - 1 - fee) < 1e-3)

# ---------------------------------------------------------------- experiments can't trade
def _bases(name):
    """The mode an experiment builds on, then its base, and so on."""
    out, info = [name], modes.mode_info(name)
    while info.get("base"):
        out.append(info["base"])
        info = modes.mode_info(info["base"])
    return out


cfg = yaml.safe_load(modes.MODES_PATH.read_text())
expect("experiments: loaded like modes, left out of modes()",
       set(modes.experiments()) >= {"r1_sp500", "r1_stop_rank", "r1_trend_hold", "r1_spy_sweep"}
       and not set(modes.experiments()) & set(modes.modes()))
expect("experiments: each builds on Focused, 4 tranches",
       all("focused_t4" in [x.get("label") and n for n, x in [(k, modes.mode_info(k)) for k in _bases(e)]]
           and load_mandate(e)["horizon"].get("tranche_days") == [1, 6, 11, 16] for e in modes.experiments()))
with tempfile.TemporaryDirectory() as tmp:
    bad = Path(tmp) / "risk_modes.yaml"
    bad.write_text(yaml.safe_dump({**cfg, "active": "r1_sp500"}))
    try:
        modes.active_mode(bad)
        expect("experiments: can't be the active mode", False)
    except ValueError:
        expect("experiments: can't be the active mode", True)

print(f"\n{'ALL PASSED' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
