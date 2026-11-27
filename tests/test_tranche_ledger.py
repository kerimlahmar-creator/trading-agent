"""Unit tests for tranche_ledger.py (pure functions; no network, no broker).

Run from the project folder:  .venv/bin/python tests/test_tranche_ledger.py
"""
import copy
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tranche_ledger as L  # noqa: E402
from strategy import new_state  # noqa: E402

fails = 0


def expect(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name)


D = pd.Timestamp("2026-10-01")
single = new_state(1000.0)
single.update(hwm=10_000.0, last_run=D, positions={
    "AAA": {"shares": 40.0, "avg_cost": 100.0, "entry_date": pd.Timestamp("2026-09-30"), "high": 110.0, "last_price": 105.0, "last_rank": 3},
    "BBB": {"shares": 20.0, "avg_cost": 200.0, "entry_date": pd.Timestamp("2026-08-03"), "high": 230.0, "last_price": 220.0, "last_rank": 9}})

# split / merge
book = L.split(single, 4, [1, 6, 11, 16], "focused_t4")
expect("split divides shares, cash and high-water mark equally",
       all(st["positions"]["AAA"]["shares"] == 10 and st["cash"] == 250 and st["hwm"] == 2500 for st in book["tranches"]))
expect("split keeps cost, entry date and high", all(st["positions"]["BBB"]["avg_cost"] == 200
                                                    and st["positions"]["BBB"]["entry_date"] == pd.Timestamp("2026-08-03")
                                                    and st["positions"]["BBB"]["high"] == 230 for st in book["tranches"]))
back = L.merge(book)
expect("merge restores the one-portfolio totals", abs(back["positions"]["AAA"]["shares"] - 40) < 1e-9 and abs(back["cash"] - 1000) < 1e-9
       and abs(back["positions"]["BBB"]["avg_cost"] - 200) < 1e-9 and abs(back["hwm"] - 10_000) < 1e-9)

# plan: a sale in one tranche is crossed against a purchase of the same stock in another
t0, t1 = new_state(0.0), new_state(1000.0)
t0["positions"]["X"] = {"shares": 10.0, "avg_cost": 90.0, "entry_date": D, "high": 100.0, "last_price": 100.0}
crosses, orders = L.plan([[{"ticker": "X", "action": "sell", "weight": 0.0, "reason": "stop_loss"}],
                          [{"ticker": "X", "action": "buy", "weight": 0.5, "reason": "new_entry", "rank": 4}]],
                         [t0, t1], {"X": 100.0}, [1000.0, 1000.0])
expect("opposite orders are crossed internally", len(crosses) == 1 and abs(crosses[0]["qty"] - 5) < 1e-9)
expect("only the net goes to the broker", len(orders) == 1 and orders[0]["side"] == "sell" and abs(orders[0]["qty"] - 5) < 1e-9
       and orders[0]["allocations"][0]["tranche"] == 0)
b2 = {"tranches": [t0, t1], "open_orders": []}
L.apply_crosses(b2, crosses, D, 366)
expect("a cross moves shares and cash at the signal close", abs(t0["positions"]["X"]["shares"] - 5) < 1e-9
       and abs(t1["positions"]["X"]["shares"] - 5) < 1e-9 and abs(t1["cash"] - 500) < 1e-9 and abs(t0["cash"] - 500) < 1e-9
       and abs(t0["realized"]["short_term"] - 50) < 1e-9)

# plan: two tranches buying the same stock make one broker order
a, b = new_state(1000.0), new_state(600.0)
_, orders = L.plan([[{"ticker": "Y", "action": "buy", "weight": 0.5, "reason": "new_entry"}],
                    [{"ticker": "Y", "action": "buy", "weight": 0.5, "reason": "new_entry"}]],
                   [a, b], {"Y": 100.0}, [1000.0, 600.0])
expect("buys of one stock from two tranches are netted into one order", len(orders) == 1 and abs(orders[0]["notional"] - 800) < 1e-6
       and sorted(x["tranche"] for x in orders[0]["allocations"]) == [0, 1])

# allocate_fills: a fill is split in proportion to what each tranche asked for, once
bk = {"tranches": [new_state(1000.0), new_state(1000.0)], "open_orders": [
    {"cid": "c1", "ticker": "Y", "side": "buy", "ref_price": 100.0, "date": "2026-10-01",
     "allocations": [{"tranche": 0, "amount": 500.0}, {"tranche": 1, "amount": 300.0}]}]}
fill = [{"client_order_id": "c1", "filled_qty": 8.0, "filled_avg_price": 101.0, "status": "filled"}]
L.allocate_fills(bk, fill, lambda o: pd.Timestamp("2026-10-02"), 366)
y0, y1 = bk["tranches"][0]["positions"]["Y"], bk["tranches"][1]["positions"]["Y"]
expect("a fill is allocated 5/3 in proportion to $500/$300", abs(y0["shares"] - 5) < 1e-9 and abs(y1["shares"] - 3) < 1e-9
       and abs(bk["tranches"][0]["cash"] - (1000 - 5 * 101)) < 1e-9 and y0["entry_date"] == pd.Timestamp("2026-10-02"))
before = copy.deepcopy(bk)
L.allocate_fills(bk, fill, lambda o: pd.Timestamp("2026-10-02"), 366)
expect("re-seeing the same fill changes nothing", bk["tranches"][0]["positions"]["Y"]["shares"] == before["tranches"][0]["positions"]["Y"]["shares"])
bk["open_orders"] = [{"cid": "old", "ticker": "Z", "side": "buy", "date": "2026-09-01", "allocations": [{"tranche": 0, "amount": 1}]}]
notes = L.allocate_fills(bk, [], lambda o: D, 366, today=D)
expect("a record never reported closed expires after a week", not bk["open_orders"] and notes)

# reconcile: the broker is the truth for shares and cash
rk = {"tranches": [new_state(100.0), new_state(100.0)], "open_orders": []}
for st, q in zip(rk["tranches"], (6.0, 4.0)):
    st["positions"]["Q"] = {"shares": q, "avg_cost": 10.0, "entry_date": D, "high": 10.0, "last_price": 10.0}
rk["tranches"][0]["positions"]["GONE"] = {"shares": 2.0, "avg_cost": 5.0, "entry_date": D, "high": 5.0, "last_price": 6.0}
notes = L.reconcile(rk, {"Q": {"qty": 9.5, "current_price": 10.0}}, 230.0)
q0, q1 = rk["tranches"][0]["positions"]["Q"]["shares"], rk["tranches"][1]["positions"]["Q"]["shares"]
expect("tranche shares are scaled to the broker's quantity", abs(q0 + q1 - 9.5) < 1e-9 and abs(q0 / q1 - 1.5) < 1e-9)
expect("a stock the broker no longer holds leaves the ledger", all("GONE" not in st["positions"] for st in rk["tranches"]))
expect("tranche cash adds up to the broker's cash", abs(sum(st["cash"] for st in rk["tranches"]) - 230.0) < 1e-6 and notes)

# due: once a month, on or after the tranche's day; every day under the temporary override
st = new_state(0.0)
expect("not due before its day", not L.due(st, 6, 5, D, False))
expect("due on its day", L.due(st, 6, 6, D, False))
st["last_rebalance"] = D
expect("not due again the same month", not L.due(st, 6, 9, D, False))
expect("due again next month", L.due(st, 6, 6, pd.Timestamp("2026-11-09"), False))
expect("due every day while the daily override is on", L.due(st, 16, 2, D, True))

print(f"\n{'ALL PASSED' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
