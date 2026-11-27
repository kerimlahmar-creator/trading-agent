# ROUND 1: Live operator (operator)

**Dossier:** DOSSIER-01-beat-spmo.md. **Addenda read:** none (no ADDENDUM-01*.md file existed in the folder when this was written).
**Round 1, independent:** no other member's report was read before this one was written.

**Position:** Build #2 (residual momentum) first. It is the only candidate that the current mandate and the existing engine can trade unchanged, and it needs price data only. Run #1 (vol-targeted SPMO) after it, as a side check of a few hours, and only once the user has said whether the account may hold ETFs at all. Rank #3, #4 and #5 below "do nothing". Nothing goes live before the October tranche migration finishes and the live account has tracked its backtest for a few months.
**Confidence:** medium

## 1. Position and why

**Ranking (what to build first, judged by the chance of passing the bar × whether the winner can actually be run live, reliably, under the current mandate):**

1. **#2 Residual momentum.** Same universe, same tranche ledger, same order count (about 9 names per tranche, already inside 25 orders per run and 20% per order). Only the score changes. The sector returns can be built from the prices already loaded and the `sector` column in `data/universe.csv`, so no new data feed is needed. The live job does need one change, described in section 2, item 7: about 3 years of price history instead of 550 days.
2. **#1 Vol-targeted SPMO.** The cheapest to research, and the simplest to run once allowed: one ticker and about 5-9 trades a year with a band (my measurement, section 3). It cannot be traded today. ETFs are excluded, it breaks the minimum position count, it breaks the maximum weight, and a single buy of 28-100% of equity trips the order-size guard, which aborts the whole run. If the user allows ETFs, plain SPMO is simpler still and is already the benchmark. So a winning #1 only matters if the user will allow ETFs but wants a volatility overlay, and that question should be put to the user first.
3. **Do nothing** (keep v1.6 running and finish the migration). In operator terms this has to happen anyway. Tranches 2-4 switch on trading days 6, 11 and 16 (about 2026-10-22, estimate). Changing strategy before then would interrupt a half-finished migration. Note: as a way to beat SPMO, "do nothing" is the worst option (see section 2, item 3).
4. **#3 Quality-momentum.** It is mandate-compliant. It adds an EDGAR fundamentals dependency, but that data changes quarterly and can be cached and checked loudly. In its favour: the live job **already** runs a Yahoo-snapshot quality screen that has never been backtested (section 2, item 4). A point-in-time version would close an existing gap between live and backtest rather than open a new one.
5. **#4 Factor-ETF rotation.** Simple in operation (8 tickers, monthly, at most 4 orders), but it is blocked twice: ETFs are excluded, and two 50% positions break the position-count, weight and order-size limits. Half of its ETFs are not on disk. If ETFs become allowed, it competes with simply holding SPMO.
6. **#5 Earnings + price momentum.** The most fragile to run live: it depends on event data that arrive every day (8-K item 2.02 filings and their time of day). If a filing is missing, the stock quietly falls back to a price-only score, which is a silent failure. It is also the longest build. It crosses my red line unless every missing value is made to fail loudly.

**Why, from this seat:**
- I gain from fewer orders, simpler state and nothing that can fail silently. #2 changes one function and keeps all the plumbing that has now been through the code paths for a split, a cross and a fill allocation. #1 and #4 need a new path that sets target weights for ETFs, splits orders, and decides whether the drawdown ladder applies. That is new code, so new failure modes.
- I lose if a candidate "wins" in the research target-weight backtester (`research/round5.py`: no stops, no ladder, no interest on cash) and then behaves differently live. Today that risk is highest for #1 and #4.
- Where my seat conflicts with the user's hope: the cheapest operational way to "beat SPMO" is not to build anything, but to settle the open question of holding SPMO. The research record already says "holding SPMO beats rebuilding it" (dossier §7). I would rather the user decide that than have a candidate approved that the account cannot trade.

## 2. Where the dossier is wrong, incomplete or mis-posed

1. **F11 quotes the base mandate, not the live one.** Live v1.6 (`focused_t4_iv`, base `focused`) overrides the base: 8-10 positions, a maximum weight of 16%, a maximum order of 20% of equity, sectors up to 50%, and a pairwise correlation limit of 0.90 (`risk_modes.yaml`, mode `focused`). The 15-20 names, 8% and 10% in F11 are the defaults in `mandate.yaml`. *Fact.*
2. **#1 and #4 break more than the ETF exclusion.** A 100% SPMO position also breaks `positions.min` (8 live, 15 base) and `max_weight` (16% / 8%). Any buy above `max_order_pct_equity` makes the run raise `SystemExit` and **abort all orders**, not just that one (`trade_alpaca.py`, `pre_trade_checks` and `run_tranched`). The engine has no order-splitting logic: I searched `trade_alpaca.py`, `strategy.py` and `broker.py` for split or chunk logic and found none. *Fact (code).* The dossier's "Reversible? Yes" row hides this build cost.
3. **"Do nothing" merges two very different options.** Keeping the agent means a v1.6 backtest Sharpe of 0.51 and a CAGR of 10.0%, 2015-01 to 2026-09 (`journey/journey.yaml`, v1.6 metrics). Holding SPMO means a Sharpe of 0.85 (F1). They should be separate rows: "keep agent, no research" and "hold SPMO, no research (needs a mandate change)".
4. **The live job already uses unbacktested fundamentals and earnings data.** `paper.quality_screen` takes Yahoo `info` snapshots (operating margin above 0, free cash flow above 0, debt/equity at most 3). It is enabled in `strategy.yaml` and passed as `candidate_ok` live. The backtest loop calls `decide(...)` without `candidate_ok` (`strategy.py:535`). `paper.earnings_soon` uses the yfinance calendar. So live is already not the backtested strategy, #3's mechanism is partly live already, and §6 ("what is not known") should say so. *Fact (code).*
5. **F10's 85% deflated Sharpe belongs to Focused T4 (v1.4), not to the live v1.6.** `journey.yaml` line 525 attributes it to "Focused T4". The difference is probably small because the Sharpe is the same (F9), but the label is wrong. *Fact.*
6. **The live record is not mentioned, and it is tiny.** The first orders went in on 2026-09-29: 15 buys (`broker_state/orders.jsonl`). On their one fill session the average buy fill was +1.08% vs that day's close (the backtest's fill price) and +0.34% vs the open, against a 0.15% budget (`broker_state/fills.csv`, n = 15, one session). That proves nothing; one day is noise. But it means the gap between backtest and live is **unmeasured** for every option, including the live one.
7. **Residual momentum needs more history than the live job loads, and the loader would not notice.** A 36-month regression needs roughly 756 or more trading days. The live job loads 550 calendar days (`trade_alpaca.py`, `start = today - 550 days`). `data.load_prices` returns the cached file whenever no ticker is missing and the data is not stale, and it never checks that the cache reaches back to the requested `start` (`data.py:134-139`). A residual score would quietly run on short history unless that check is added. *Fact (code).* This is the "data that can fail silently" case; it is fixable but must be on the build list.
8. **Cash yield and execution rules for #1 and #4 are unspecified.** The research backtester earns nothing on cash (`round5.py`: equity = cash + holdings, no interest added). "The rest in T-bills" means either crediting ^IRX, which a paper account probably does not earn *(assumption)*, or holding a T-bill ETF, which is another ETF. The size is small: about 0.23% a year *(estimate: mean ^IRX 2.22% × mean cash share 10.4% under #1's rule)*. More important, #1 has no execution rule. Recomputed daily it trades on 97 days a year. The band width and rebalance timing are extra tuning knobs that E7 does not count.
9. **The bar is mis-posed against the mandate.** SPMO's −30.9% is deeper than `risk.max_drawdown_hard: 0.30`, so the proposed bar would pass a candidate that breaks the mandate. Live, the drawdown ladder (cut to 75% invested at −22%, halt at −30%; implemented in `strategy.py` around line 197) acts on any strategy run through `decide`. The target-weight backtester has no ladder. The bar should state whether the ladder applies to each candidate, and judge the candidate with it on if it will run with it on. It should also add operational pass conditions: 25 orders per run or fewer, every buy within the order cap, and stated turnover.
10. **ETF inception dates (§6) are an open item I could not close.** My recollection is that QUAL, USMV and VLUE all started before 2014, which would cover a 12-month lookback from Oct 2015 *(assumption, not checked; no web search)*. I searched the project's `.py`, `.yaml` and `.md` files outside the council folder for QUAL, USMV and VLUE and found no data or code for them (one false match, "EQUAL"). That does not mean the data is unavailable.

## 3. Evidence

| Claim | Type | Source or method |
|---|---|---|
| Live v1.6 limits: 8-10 names, 16% maximum weight, 20% maximum order, sectors up to 50% | fact | `risk_modes.yaml`, modes `focused` → `focused_t4` → `focused_t4_iv` |
| A buy above the order cap aborts the whole run | fact | `trade_alpaca.py`, `pre_trade_checks` and `run_tranched` (`raise SystemExit`) |
| The engine has no order-splitting logic | fact (search) | grep for split/chunk in `trade_alpaca.py`, `strategy.py`, `broker.py`: nothing found |
| The quality screen runs live but not in the backtest | fact | `paper.py:68-95`; `strategy.yaml` `quality_screen.enabled: true`; `strategy.py:535` calls `decide` without `candidate_ok` |
| Live price history is 550 days; the cache never checks the start date | fact | `trade_alpaca.py` (`start`); `data.py:131-151` |
| v1.6 backtest: Sharpe 0.51, CAGR 10.0%, worst drawdown −29.1% | fact | `journey/journey.yaml`, v1.6 entry |
| Live record: 15 buys on 2026-09-29; average fill +1.08% vs that day's close; budget 0.15% | fact (n = 1 session) | `broker_state/orders.jsonl`, `fills.csv`, read with pandas |
| #1's rule (exposure = min(1, 0.18 ÷ SPMO's 63-day volatility)), 2015-10 to 2026-09: below 100% invested on 38% of days; median exposure 1.0; minimum 0.28 | estimate | Exposure path only, computed from `research/data/etfs.pkl`. No returns or Sharpe were computed, so this is not a backtest of the candidate. |
| #1 order load: daily rule, 97 trade days a year, 0.91 one-way turnover a year; 5-point band, 9 trades a year, largest trade 28% of equity; 10-point band, 4.6 trades a year, largest 37%; monthly, 5.7 trades a year, largest 64% | estimate | Same exposure path with the band or schedule applied |
| #1 was about 28-33% invested from late March to mid-June 2020, while SPMO climbed back to its old peak (back by 2020-07-08, F2) | estimate | Weekly exposure path, Feb-Jul 2020 |
| The October migration ends on trading day 16, about 2026-10-22 | estimate | `risk_modes.yaml` `tranche_days: [1, 6, 11, 16]`; NYSE trading calendar counted by hand (assumes no unusual closures) |
| Paper cash earns no interest | assumption | Not checked; no broker calls were allowed |
| QUAL, USMV and VLUE started before 2014 | assumption | Recollection; not verified |

## 4. Risks from this seat

- **#1 and #4:** the quiet failure is a backtest that ignores the ladder, the order caps and the cash yield. Deployed, the first rebalance aborts on the order-size guard, or the ladder fires at −22% and the live curve leaves the backtest just when it matters (in 2020, #1's rule was already at about 30% invested). The loud failure is an aborted run, which is at least visible.
- **#2:** the quiet failure is the short-history cache (section 2, item 7). A stock with under 36 months of history must be clearly marked ineligible, not scored on a short regression. Beyond that it uses the plumbing that already works.
- **#3:** quiet failures are fundamentals that are missing or late, so a name is dropped by the screen, and differences between the Yahoo and EDGAR definitions. The current screen fails closed and silently, with only a note per name in the report.
- **#5:** the quietest failure of all. A missed or mistimed 8-K changes the score without any error.
- **Do nothing:** no new operational risk. The risk is that the user keeps comparing a 0.51-Sharpe agent with a 0.85-Sharpe ETF, and an unmeasured live/backtest gap, for months.
- **Any switch during October** would merge and re-split the tranches mid-migration. `run_tranched` handles a schedule change by merging and re-splitting, so it works, but it resets the staggering and produces a large burst of orders.

## 5. The cheapest decisive step

**Ask the user one question before any build: "If a candidate beats SPMO only by holding ETFs, will you change the mandate to allow ETFs (and positions up to 100%, with split orders)?"** It costs nothing, and it decides whether #1 and #4 are research or just curiosity.

For #2, the cheapest technical step is a half-day check run as part of the build, before any scoring: add the start-date check to the cache and confirm on disk (`research/data/pit_prices.pkl`) how many PIT members on each rebalance date have 36 months or more of history.

**Results stated now that would change my position:**
- If the user says **yes to ETFs**: #1 moves to first place (hours of work, one ticker, easiest to run), and #4 moves above "do nothing". Even then I would want the band and order-splitting rules fixed in advance as part of the trial.
- If **more than 15% of the PIT S&P 500+400 members on a typical rebalance date have under 36 months of history**: I would ask for #2 with a 24-month regression fixed in advance. If that is also above 15%, #2 drops below "do nothing" for me, because its universe would quietly differ from the live one.
- If the first 3 months of live fills show a gap above 0.5% a year against the 0.15%-per-side budget: no candidate should be approved on backtest numbers until the cost assumption is fixed.

## 6. Conditions and red lines

**I support taking any candidate live only if:**
- It is tested in the backtester it will run with, including the stops and ladder, or with an explicit, user-approved waiver of the ladder for that strategy.
- It stays within 25 orders per run, every buy is within the order cap of its mode, and its turnover is reported.
- Every data input fails loudly: no score silently computed on missing or short data.
- It goes live through a dry run of at least one full tranche cycle (one month), after the October migration has finished.
- `active: standard`, or the previous mode, remains a one-line revert.

**Red lines:** margin or gross exposure above 100%; daily large rebalances (#1 without a band); event data that degrades silently (#5 as specified); any switch of the live mode before the v1.6 migration finishes.

## 7. One line

Build residual momentum first because the account can actually run it; ask the user about ETFs before spending even hours on vol-targeted SPMO; and leave the live agent alone until its migration finishes and its live fills can be measured against the backtest.
