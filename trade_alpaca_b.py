"""Account B: the insider-founder-innovation strategy on a SECOND Alpaca PAPER account, with Risk x2 rules.

Runs trade_alpaca.main unchanged, with account B's own pieces swapped in:
  - credentials: env ALPACA_PAPER_B_KEY / ALPACA_PAPER_B_SECRET, else Keychain services alpaca-paper-b-key /
    alpaca-paper-b-secret. Never account A's keys (no fallback), paper keys only, paper endpoint only.
  - state and reports: broker_state_b/, reports_alpaca_b/. Kill switches: KILL_SWITCH (both accounts) and
    KILL_SWITCH_B (this one; it blocks real orders but still allows --check and --dry-run).
  - rules: the riskx2 mode (risk_modes.yaml), pinned; `active` is never read or changed.
  - selection: strategy.rank is replaced in this process only. Candidates are the stocks in
    insider_founder/data/signal.csv (built by insider_founder/signals.py), ranked by its score, after the usual
    eligibility filters (price, liquidity, history, no huge 1-month jump) but without the 200-day-average filter.
  - account check: the first run records B's account number in broker_state_b/account.txt; later runs refuse if the
    keys point at a different account.

  .venv/bin/python trade_alpaca_b.py --check      read-only checks
  .venv/bin/python trade_alpaca_b.py --dry-run    plan without orders
  .venv/bin/python trade_alpaca_b.py              trade (paper)
"""
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

import broker as B
import strategy as ST
import trade_alpaca as T
from alpaca.common.enums import BaseURL
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.trading.client import TradingClient

ROOT = Path(__file__).resolve().parent
SIGNAL = ROOT / "insider_founder" / "data" / "signal.csv"
SIGNAL_META = ROOT / "insider_founder" / "data" / "signal_meta.json"
MAX_SIGNAL_AGE_DAYS = 4
MODE = "riskx2"

T.STATE_DIR = ROOT / "broker_state_b"
T.STATE_PATH = T.STATE_DIR / "state.json"
T.REPORT_DIR = ROOT / "reports_alpaca_b"
_load_mandate, _load_params = T.load_mandate, T.load_params
T.load_mandate = lambda *a, **k: _load_mandate(MODE)
T.load_params = lambda *a, **k: _load_params(MODE)


def _keychain(service):
    r = subprocess.run(["security", "find-generic-password", "-s", service, "-w"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def broker_b():
    key = os.environ.get("ALPACA_PAPER_B_KEY") or _keychain("alpaca-paper-b-key")
    secret = os.environ.get("ALPACA_PAPER_B_SECRET") or _keychain("alpaca-paper-b-secret")
    if not key or not secret:
        raise SystemExit("No credentials for account B. Store the SECOND paper account's keys with:\n"
                         '  security add-generic-password -a "$USER" -s alpaca-paper-b-key -w\n'
                         '  security add-generic-password -a "$USER" -s alpaca-paper-b-secret -w')
    if not key.startswith("PK"):
        raise SystemExit("Refusing: account B's key is not a paper-trading key (paper keys start with 'PK').")
    if key == (os.environ.get("ALPACA_PAPER_KEY") or _keychain(B.KEY_SERVICE)):
        raise SystemExit("Refusing: account B's key is the same as account A's (v1.6).")
    client = TradingClient(key, secret, paper=True)
    if client._base_url != BaseURL.TRADING_PAPER:
        raise SystemExit("Refusing: account B's client is not pointed at the paper endpoint.")
    br = B.PaperBroker(client=client, data_client=StockHistoricalDataClient(key, secret))
    acct = str(br.account()["account"])
    a_suffix = account_a_number()
    if a_suffix and acct.endswith(a_suffix):
        raise SystemExit("Refusing: the keys stored for account B open the v1.6 account (A). Generate keys while the NEW "
                         "paper account is selected in the Alpaca dashboard, and store them as alpaca-paper-b-*.")
    T.STATE_DIR.mkdir(exist_ok=True)
    rec = T.STATE_DIR / "account.txt"
    if rec.exists() and rec.read_text().strip() != acct:
        raise SystemExit("Refusing: account B's keys now point at a different Alpaca account than the one recorded.")
    if not rec.exists():
        held = br.positions()
        if len(held):
            raise SystemExit(f"Refusing to adopt account ...{acct[-4:]} as account B: a new paper account should be empty, "
                             f"but this one holds {len(held)} positions.")
        rec.write_text(acct + "\n")
    return br


def account_a_number():
    """The end of v1.6's account number as its newest report prints it ('…E6B0' -> 'E6B0'); None if no report."""
    import re
    reports = sorted((ROOT / "reports_alpaca").glob("*.md"), key=lambda p: p.stat().st_mtime)
    for p in reversed(reports):
        m = re.search(r"\*\*paper\*\* account \W*(\w+)", p.read_text())
        if m:
            return m.group(1)
    return None


def load_signal():
    if not SIGNAL.exists() or not SIGNAL_META.exists():
        raise SystemExit("No signal file. Run: .venv/bin/python insider_founder/signals.py build")
    s = pd.read_csv(SIGNAL, index_col="ticker")["score"]
    return s[s > 0]


_ready_to_rank = T.ready_to_rank


def ready_to_rank_b(close, uni):
    """The monthly trades need a signal that is at most 4 days old, and a price for each of its stocks."""
    as_of = json.loads(SIGNAL_META.read_text())["as_of"]
    age = (date.today() - date.fromisoformat(as_of)).days
    if age > MAX_SIGNAL_AGE_DAYS:
        raise T.NotReady(f"the signal is {age} days old (as of {as_of}), and {MAX_SIGNAL_AGE_DAYS} are the limit")
    return _ready_to_rank(close, uni, ["SPY", *load_signal().index.intersection(uni["ticker"])])


T.ready_to_rank = ready_to_rank_b


def rank_b(feat, i, sectors, params, mandate, exclude=(), universe=None):
    """Signal stocks that pass the eligibility filters, best score first (no 200-day filter)."""
    row, ok = ST._rows(feat, i, sectors, params, mandate, exclude, universe)
    sig = load_signal()
    r = row[ok & row.index.isin(sig.index)].copy()
    if r.empty:
        return r
    r["score"] = sig.reindex(r.index)
    r["sector"] = sectors.reindex(r.index)
    r = r.loc[[t for t in sig.index if t in r.index]]       # the signal's order, because it also settles equal scores
    r["rank"] = np.arange(1, len(r) + 1)
    return r


ST.rank = rank_b

SOURCES_B = ("SEC Form 4 insider filings (sec.gov); SEC XBRL R&D data (data.sec.gov); verified founder-CEO list; "
             "Yahoo Finance prices and fundamentals snapshot (quality screen)")
_describe = T.describe


def describe_b(o, ranked, feat, i, state, mandate, sel):
    """The engine's recommendation record, with the thesis and risks rewritten for account B's signal."""
    rec = _describe(o, ranked, feat, i, state, mandate, sel)
    rec["sources"] = SOURCES_B
    t = o["ticker"]
    if o["action"] != "buy" or ranked is None or t not in ranked.index:
        return rec
    r = ranked.loc[t]
    s = pd.read_csv(SIGNAL, index_col="ticker").loc[t]
    parts = []
    if s["insider"] > 0:
        n = int(s["n_insiders"])
        parts.append(f"{'a cluster of ' if bool(s['cluster']) else ''}{n} insider{'s' if n > 1 else ''} bought shares on the "
                     f"open market (latest Form 4 filed {s['latest_filed']})")
    if s["innovation"] > 0:
        parts.append(f"R&D is {s['rd_me']:.1%} of market value (top fifth"
                     f"{', plus a large R&D increase' if str(s['eberhart']) == 'True' else ''})")
    if s["founder"] > 0:
        parts.append("the CEO is a founder")
    rec["thesis"] = (f"Ranks #{int(r['rank'])} of {len(ranked)} on account B's signal (score {s['score']:.1f}): "
                     + "; ".join(parts) + ". Published research found these predict higher returns; expect much less "
                     f"than published. Fundamentals check: {o.get('note') or 'n/a'}.")
    rec["invalidation"] = (f"Its signal lapses (no qualifying insider purchase in 180 days and no other signal), it falls "
                           f"out of the top {sel['hold_rank_max']} at a monthly review, or a stop is hit.")
    earn = [x for x in str(rec.get("key_risks", "")).split("; ") if x.startswith("EARNINGS")]
    rec["key_risks"] = "; ".join([f"{r['sector']} sector", f"{r['vol']:.0%} annualized volatility",
                                  "insider and R&D signals are noisy and their published edge shrinks"] + earn)
    return rec


T.describe = describe_b
HEADER = ("> **Account B** (second paper account): ranked by the insider-buying + innovation + founder-led signal in "
          "insider_founder/STRATEGY.md, not by momentum. Risk x2 rules and the engine's quality screen apply.\n")


def tag_report(start):
    """Add the account B header to every report written (or rewritten) since `start`."""
    for p in [p for p in T.REPORT_DIR.glob("*.md") if p.stat().st_mtime >= start]:
        lines = p.read_text().splitlines(keepends=True)
        if lines and HEADER not in "".join(lines):
            p.write_text("".join(lines[:1] + ["\n", HEADER] + lines[1:]))


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Account B (second paper account): insider-founder-innovation, Risk x2 rules")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true", help="connection check only")
    g.add_argument("--dry-run", action="store_true", help="decide but submit nothing")
    ap.add_argument("--force", action="store_true", help="rerun even if already run today")
    args = ap.parse_args(argv)
    if (ROOT / "KILL_SWITCH_B").exists() and not (args.check or args.dry_run):
        raise SystemExit("KILL_SWITCH_B is present: account B is halted (checks and dry runs still work).")
    if not args.check:
        load_signal()
    T.REPORT_DIR.mkdir(exist_ok=True)
    import time
    start = time.time()
    out = T.main(args, broker=broker_b())
    tag_report(start)
    return out


if __name__ == "__main__":
    main(sys.argv[1:])
