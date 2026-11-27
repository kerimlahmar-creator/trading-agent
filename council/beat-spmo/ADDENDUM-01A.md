# ADDENDUM 01A: corrections to DOSSIER 01

**Wins over DOSSIER-01-beat-spmo.md and earlier addenda where they conflict.** Corrections and
measurements only. No member's position, vote or reasoning appears here.

Items are numbered on from the previous addendum so every correction has one stable number. Verdict references (Vnn) point to VERIFICATION.md. This addendum covers the verifier's dossier pass and dossier errors that members reported. Corrections to claims made in Round 1 reports follow in ADDENDUM-01B.

## 1. F6: rounds 1-4 had 2 passes, not 0

- **The dossier said:** rounds 1-4 had 16 variants and 0 passed.
- **Correct:** 2 of 16 passed. Both were round 2 #10, the SPMO + agent blends (50/50 and 70/30). The 14 rule changes to the agent passed 0 of 14.
- **Source:** `backtest_results/round2.md`; `journey/journey.yaml` (V9).
- **Found by:** verifier.
- **Matters because:** the record of what has failed, and the hold-SPMO question.

## 2. Close relatives of #1 and #2 were already tested in this project

- **The dossier said:** "No candidate has been backtested" (§6), and F6 listed only rounds 1-4.
- **Correct:** the five candidates as specified have not been run, but close relatives were tested earlier (Phase 3, `research/REPORT.md`, `research/results/strategy_tests.md`, `research/results/factor_tests.md`):
  - A 20% portfolio vol target on the agent engine made 8.0%, Sharpe 0.39, worst drawdown −36.7%, against the baseline's 9.1%, 0.42, −36.1% (REPORT H3: "did not help").
  - A residual 12-1 momentum signal: top quintile minus equal-weight was −0.01%/month (t −0.03) in 2014-21 and +0.40%/month (t 1.51) in 2022-26.
  - The skeptic seat also cites a residual 12-1 signal inside the agent engine at Sharpe 0.33 vs 0.42 (strategy_tests.md variant 14). That is being verified in the second pass, along with exactly which residual model, engine and universe each test used.
- **Source:** V38, V30; `research/REPORT.md` §4.4 and H3.
- **Found by:** skeptic seat and verifier.
- **Matters because:** whether #1 and #2 are new mechanisms or re-tests.

## 3. F11: the live mode overrides the base mandate's portfolio limits

- **The dossier said:** positions 15-20, max weight 8%, sector max 25%, max order 10%.
- **Correct:** those are `mandate.yaml` defaults. The live mode (`focused_t4_iv`, inheriting from `focused` in `risk_modes.yaml`) sets 8-10 positions, 16% max weight, 50% sector max, 20% max order and 4% min weight. Not overridden: the ETF exclusion, gross exposure ≤ 1.00, no shorting, and the 30% hard drawdown limit. A mode can override portfolio limits but not the universe's ETF exclusion.
- **Source:** `risk_modes.yaml` lines 71-95 (V18).
- **Found by:** operator seat, risk seat (in part) and verifier.
- **Matters because:** Q3, which candidates can be traded.

## 4. §6: #1 and #4 break more mandate rules than the ETF exclusion

- **The dossier said:** #1 and #4 need the account to be allowed to hold ETFs.
- **Correct:** as written they also breach:
  - the minimum position count;
  - the maximum weight per position;
  - `cash.max_normal: 0.15` (#1's T-bill sleeve, whenever exposure is below 85%). A T-bill ETF would itself be an ETF.
  - the per-order cap. A buy above it makes `trade_alpaca.py` abort the whole run, and no order-splitting logic exists (operator seat, being verified in the second pass).
- **Source:** `mandate.yaml`, `risk_modes.yaml` (V19).
- **Found by:** skeptic, risk and operator seats, and verifier.
- **Matters because:** Q3, and the build cost of #1 and #4.

## 5. Stock price data starts 2013-06-03, too late for a 36-month regression at 2015-10-12

- **The dossier said:** #2 is "1-2 days" with data mostly on disk.
- **Correct:** every stock price panel on disk starts 2013-06-03. A 36-month residual regression at 2015-10-12 has only about 28 months. A full signal needs either a refetch back to about 2012-10, or a later start (about 2016-06), or a shorter window. Each of those is a stated choice.
- **Source:** index of `round1_inputs.pkl`, `ohlcv.pkl`, `pit_prices.pkl`, `data/prices*.pkl`.
- **Found by:** statistician and data seats (also noted by the risk seat).
- **Matters because:** #2's cost and its window.

## 6. Sector labels are on disk; they are current, not point-in-time

- **The dossier said:** #2 "needs sector ETF or sector-return data" (F13: sector ETFs not on disk).
- **Correct:** sector labels exist for 1,144 tickers (`round1_inputs.pkl['sectors']`, `data/universe.csv`), so sector returns can be built from member prices. The labels are today's Yahoo sectors, not point-in-time GICS. GICS changed in 2016 (Real Estate), 2018 (Communication Services) and 2023, and 13 removed names are "Unknown". The sector ETFs XLRE and XLC launched 2015-10-07 and 2018-06-18 (data seat; second-pass check).
- **Source:** V22; `research/pit_universe.py`.
- **Found by:** researcher, statistician, skeptic, data and risk seats, and verifier.
- **Matters because:** #2's design (sector vs FF3 vs market-only residual).

## 7. F5: SPMO's early price series is stale

- **The dossier said:** SPMO 63-day vol min 5.3%, median 15.5%, max 63.7%.
- **Correct:**
  - The numbers reproduce, but SPMO's Yahoo close is unchanged from the previous day on 70-71% of 2015 days, 81% of 2016 days and 54% of 2017 days. For MTUM and SPY the share is 0-2%.
  - Daily vol is therefore understated until about late 2017, and the 5.3% minimum (2017-01-13) is an artifact.
  - From 2018: min 7.4%, median 17.1%.
  - SPMO's 63-day vol is above 18% on 37-38% of days overall and on 47% of days from 2018.
- **Source:** V8; recomputed from `research/data/etfs.pkl`.
- **Found by:** data seat and verifier.
- **Matters because:** #1's signal and fills in 2015-17, #4's SPMO leg, and every SPMO benchmark statistic.

## 8. Sharpe frequency moves SPMO's Sharpe by about 0.1

- **The dossier said:** nothing about frequency. The project convention is daily excess Sharpe.
- **Correct:** over the same window, SPMO's Sharpe is 0.85 from daily returns and 0.96-0.97 from monthly returns (MTUM 0.70 vs 0.80, SPY 0.75 vs 0.84, QQQ 0.84 vs 0.94). The bar must name one frequency, and the candidate and SPMO must run through the same code.
- **Source:** V8; data seat's computation from `etfs.pkl`.
- **Found by:** data seat and verifier.
- **Matters because:** Q2. The frequency choice is about twice the proposed 0.05 margin.

## 9. §3: the proposed bar's drawdown leg is looser than the mandate, and its July-2019 leg is looser than round 5's

- **The dossier said:** "median worst drawdown no deeper than −30.9%", and "Sharpe from July 2019 not lower", described as mirroring round 5 plus a 0.05 margin.
- **Correct:**
  - SPMO's −30.9% is deeper than `risk.max_drawdown_hard: 0.30`, so the leg as written admits a mandate breach. Because it is a median, it also ignores the worst schedule.
  - Round 5 required the July-2019 Sharpe to be strictly **higher**, not "not lower".
  - COUNCIL.md says "most schedules" where the dossier says "at least two-thirds".
- **Source:** `mandate.yaml`; `research/round5.py` line 157 (V25).
- **Found by:** risk, skeptic, operator and statistician seats (drawdown leg); verifier (July-2019 leg).
- **Matters because:** Q2.

## 10. E8: the Sharpe standard-error arithmetic

- **The dossier said:** SE ≈ 1/√11 ≈ 0.30, and the paired difference SE is "much smaller".
- **Correct:**
  - 1/√11 is the SE only at a Sharpe of 0. The cited formula gives 0.35 at SPMO's 0.85. The Mertens daily SE in `evaluation.py` gives 0.307.
  - The paired-difference SE (Jobson-Korkie/Memmel, iid) is about 0.13 at ρ 0.95, 0.11 at 0.96, 0.08 at 0.98 and 0.06 at 0.99 (verifier). The statistician's √(2(1−ρ)/T) gives about 0.10 at ρ 0.95, and a block bootstrap on MTUM-SPMO gives 0.089.
  - So a 0.05 gap is t ≈ 0.4-0.5 at ρ 0.95.
- **Source:** V34; the statistician seat's bootstrap (second-pass check).
- **Found by:** statistician seat and verifier.
- **Matters because:** Q2, whether the test can detect the margin.

## 11. E3: the crash literature points at the short leg

- **The dossier said:** momentum crashes concentrate in low-quality / high-beta stocks, and a profitability screen reduces crash exposure.
- **Correct:** Daniel & Moskowitz (2016, JFE) place momentum crashes mainly in the **past-loser (short) leg** during rebounds, which a long-only account does not hold. No primary study was found showing that a profitability screen reduces a long-only momentum book's crash risk. Searched: web and `research/REPORT.md` §4.8. Not finding one does not prove none exists.
- **Source:** V31.
- **Found by:** verifier; also researcher and skeptic seats.
- **Matters because:** #3's rationale.

## 12. Minor corrections

- **F3:** SPMO's 2026 return to Sep 29 is **27.5%**. 27.8% runs to Sep 30 (V6).
- **F10:** the live v1.6 mode's deflated-Sharpe probability is **86%**. 85% belongs to Focused T4 (v1.5) (V16). Its source is `journey.yaml` and round 4, not "memory".
- **F8:**
  - #2a's window starts **2016-11-02**.
  - Its drawdown "fail" was a floating-point tie at −30.9475% (it fails on other tests anyway).
  - The SPY long-history check's Sharpe from July 2019 was **0.46 vs 0.70** for SPY held (V12, V13).
- **F12:** `etfs.pkl` runs to 2026-09-30. ETF inceptions confirmed:
  - QUAL 2013-07-16, USMV 2011-10-18, VLUE, SIZE and MTUM 2013-04-16, SPMO 2015-10-09.
  - SPMO has no 12-month return until about 2016-10. All the others cover Oct 2015 plus a 12-month lookback.
- **Persona card (risk):** "168 days below −30%" belongs to an earlier mode with a −42% drawdown, not to v1.6. v1.6's per-schedule worst drawdowns are −28.1% to −29.6% (risk seat; second-pass check).

## 13. Facts the dossier omitted

- **Survivorship gap for stock pickers (#2, #3, #5):**
  - At 2015-10-12 only about 78% of S&P 500 members (71% of S&P 500+400) have prices on disk. That rises to about 98% by 2025.
  - It does not affect ETF-based candidates (#1, #4).
  - Data seat; second-pass check.
- **The live job is not the backtested strategy:**
  - `paper.quality_screen` (Yahoo snapshot: operating margin > 0, FCF > 0, D/E ≤ 3) runs live, but the backtest calls `decide` without it.
  - Live loads 550 days of prices.
  - Operator seat; second-pass check.
- **SPMO was added to `factor_benchmarks` on 2026-09-30** (mandate comment). The mandate's primary stated benchmark is SPY, with `min_sharpe: 0.8`. Found by: skeptic seat.
- **Deflated Sharpe:**
  - The project's deflated-Sharpe test (`evaluation.sharpe_stats`) compares a Sharpe with a luck hurdle of about 0.185 (292 trials, variance 0.0041), not with SPMO.
  - SPMO itself scores about 98.5-100% on it, so it adds no hurdle to a "beat SPMO" comparison.
  - Found by: statistician and skeptic seats; second-pass check.
- **Cederburg et al. (2020, JFE):**
  - The abstract reports that vol-managed versions of 103 equity strategies do not systematically beat the unmanaged ones out of sample.
  - The risk seat reports that momentum is among the exceptions.
  - Second-pass check.

## Disagreements recorded, not adjudicated

Pending the second pass; see ADDENDUM-01B.

## Standing instruction

Check this record too. Report anything further, and prefer checking a source or running the
analysis over arguing about it.
