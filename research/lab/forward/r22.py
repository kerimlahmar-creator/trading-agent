"""Forward test for round 22 (small-cap momentum), started 2026-10-02 at the user's request even though the gate failed
(journey/journey.yaml, "Round 22 forward test started"). Not a pass; nothing is traded on it.

Rule (round 22's pre-registered window rule): DWAS bought and held vs SPMO, daily total returns from Yahoo's adjusted
closes, fund fees included. Base = the 2026-10-02 close; only later prices are used. Each completed trading day is
appended once to r22.csv. Days are never rewritten.
Checkpoints: 2027-10-04 (one year, report only) and 2029-10-02 (three years, judged: Sharpe >= SPMO + 0.05 and worst
drawdown no deeper).

  .venv/bin/python research/lab/forward/r22.py update   append new completed days, rewrite r22.md
  .venv/bin/python research/lab/forward/r22.py status   print r22.md
"""
import math
import sys
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

HERE = Path(__file__).resolve().parent
CSV, MD = HERE / "r22.csv", HERE / "r22.md"
BASE, CANDIDATE, BENCH = "2026-10-02", "DWAS", "SPMO"
CHECKPOINTS = [("2027-10-04", "one year: report only"), ("2029-10-02", "three years: judged on the window bar")]
COLS = ["date", "dwas_close", "spmo_close", "dwas_ret", "spmo_ret", "rf"]
BIG_MOVE = 0.25


def load():
    if CSV.exists():
        return pd.read_csv(CSV, parse_dates=["date"])
    return pd.DataFrame(columns=COLS)


def completed_today_cutoff():
    """Last date whose close is final: today once it's past 16:30 New York time, otherwise yesterday."""
    now = datetime.now(ZoneInfo("America/New_York"))
    today = pd.Timestamp(now.date())
    return today if now.time() >= time(16, 30) else today - pd.Timedelta(days=1)


def download():
    import yfinance as yf
    start = (pd.Timestamp(BASE) - pd.Timedelta(days=10)).strftime("%Y-%m-%d")
    end = (pd.Timestamp.now() + pd.Timedelta(days=2)).strftime("%Y-%m-%d")
    px = yf.download([CANDIDATE, BENCH, "^IRX"], start=start, end=end, auto_adjust=True, progress=False)["Close"]
    px.index = pd.DatetimeIndex(px.index).tz_localize(None).normalize()
    return px


def update():
    rows = load()
    px = download()
    cutoff = completed_today_cutoff()
    px = px[px.index <= cutoff]
    base = pd.Timestamp(BASE)
    warnings, notes = [], []
    if rows.empty:
        if base not in px.index or px.loc[base, [CANDIDATE, BENCH]].isna().any():
            MD.write_text(f"# Forward test r22: small-cap momentum (DWAS) vs SPMO\n\nWaiting for Yahoo to post the {BASE} "
                          "base close; the next update retries.\n")
            print(MD.read_text())
            return
        rows = pd.DataFrame([{"date": base, "dwas_close": px.loc[base, CANDIDATE], "spmo_close": px.loc[base, BENCH],
                              "dwas_ret": float("nan"), "spmo_ret": float("nan"), "rf": float("nan")}])
    last = rows["date"].max()
    pair = px[[CANDIDATE, BENCH]]
    irx = px["^IRX"].ffill()
    new = []
    dates = list(pair.index)
    for i, d in enumerate(dates):
        if d <= last or i == 0:
            continue
        prev = dates[i - 1]
        if prev != last:   # each new return must start from the last recorded close
            warnings.append(f"{d.date()}: the download has no row for the last recorded day {last.date()}; stopped here")
            break
        cur, before = pair.loc[d], pair.loc[prev]
        if cur.isna().any() or before.isna().any():
            if d == dates[-1]:
                notes.append(f"{d.date()}: close not posted by Yahoo yet; the next update adds it")
            else:
                warnings.append(f"{d.date()}: missing close ({cur.to_dict()}); stopped here, will retry next run")
            break
        r = cur / before - 1
        for t, v in r.items():
            if abs(v) > BIG_MOVE:
                warnings.append(f"{d.date()}: {t} moved {v:+.1%} in a day; check before trusting it")
        rf = (irx.loc[:d].iloc[-1] / 100) / 252 if irx.loc[:d].notna().any() else 0.0
        new.append({"date": d, "dwas_close": cur[CANDIDATE], "spmo_close": cur[BENCH],
                    "dwas_ret": r[CANDIDATE], "spmo_ret": r[BENCH], "rf": rf})
        last = d
    if new:
        rows = pd.concat([rows, pd.DataFrame(new)], ignore_index=True)
    rows.to_csv(CSV, index=False, date_format="%Y-%m-%d")
    MD.write_text(summary(rows, warnings, len(new), notes))
    print(MD.read_text())


def stats(r, rf):
    eq = (1 + r).cumprod()
    peak = eq.cummax().clip(lower=1.0)          # the base close counts as the first high
    out = {"total": float(eq.iloc[-1] - 1), "max_dd": float(min((eq / peak - 1).min(), 0.0))}
    if len(r) >= 63:
        ex = r - rf
        out["cagr"] = float(eq.iloc[-1] ** (252 / len(r)) - 1)
        out["vol"] = float(r.std(ddof=1) * math.sqrt(252))
        out["sharpe"] = float(ex.mean() / ex.std(ddof=1) * math.sqrt(252)) if ex.std(ddof=1) > 0 else float("nan")
    return out


def summary(rows, warnings, added, notes=()):
    pct = lambda x: f"{x:+.1%}"  # noqa: E731
    d = rows.dropna(subset=["dwas_ret", "spmo_ret"])
    lines = ["# Forward test r22: small-cap momentum (DWAS) vs SPMO", "",
             f"Started at the {BASE} close at the user's request, after round 22's gate failed (a 0.1-point drawdown tie). "
             "Not a pass; nothing is traded on it.", ""]
    if d.empty:
        lines += ["No completed trading days after the base close yet.", ""]
    else:
        a, b = stats(d["dwas_ret"], d["rf"]), stats(d["spmo_ret"], d["rf"])
        lines += [f"Through {d['date'].max().date()} ({len(d)} trading days; {added} added this run):", "",
                  "| | Total return | Worst drawdown | CAGR | Volatility | Sharpe |", "|---|---|---|---|---|---|"]
        for lab, s in ((CANDIDATE, a), (BENCH, b)):
            extra = (f"{s['cagr']:.1%} | {s['vol']:.1%} | {s['sharpe']:.2f}" if "sharpe" in s else "n/a | n/a | n/a (under 63 days)")
            lines.append(f"| {lab} | {pct(s['total'])} | {s['max_dd']:.1%} | {extra} |")
        lines += ["", f"- Daily return correlation: {d['dwas_ret'].corr(d['spmo_ret']):.2f}" if len(d) > 2 else "- Correlation: n/a",
                  f"- {CANDIDATE} ahead on {int((d['dwas_ret'] > d['spmo_ret']).sum())} of {len(d)} days", ""]
    lines += ["Checkpoints: " + "; ".join(f"{c} ({w})" for c, w in CHECKPOINTS), ""]
    lines += [f"Note: {n}" for n in notes] + ([""] if notes else [])
    if warnings:
        lines += ["Warnings:"] + [f"- {w}" for w in warnings] + [""]
    return "\n".join(lines)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "update":
        update()
    else:
        print(MD.read_text() if MD.exists() else "no forward data yet; run update")
