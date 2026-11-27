# ROUND 2: Data manager (point-in-time data) (data)

**Read:** ROUND1-TALLY.md, every ADDENDUM-01* (01A items 1-13, 01B items 14-25), all six Round 1 reports, and VERIFICATION.md (rows V69-V80, V97).

**Vote:** A
**Changed from round 1:** no. The vote is unchanged. One Round 1 condition is relaxed: my Round 1 line "never sector residuals" for #2 is withdrawn, because a check I ran this round (section 3, item c) shows that the look-ahead from today's sector labels moves at most 2 of the top 20 names. The relaxation responds to ADDENDUM-01B item 25's disagreement 1 and the researcher's Round 1 report, and it rests on my own measurement, not on argument.
**Confidence:** medium

## 1. Vote and reason

I vote **A: #1 first, under a corrected bar, with the pre-2015 mechanism check before it.** The reasons come from this seat's mandate (no look-ahead, no survivorship bias, frozen inputs), not from any expectation that #1 beats SPMO. Like every other seat, I put the odds of an honest pass as low.

1. **A is the only option whose inputs are complete, survivorship-free and already frozen.** SPMO, SPY, MTUM and ^IRX are in `research/data/etfs.pkl` (frozen 2026-09-30) and `round5_funds.pkl` (SPY and ^IRX from 2002-07). A data artifact cannot produce #1's result, except through the two known issues: stale SPMO prices in 2015-17 (01A item 7) and the one-day signal lag. Both are fixable by specification (below).
2. **B's data risks are real but smaller than I claimed in Round 1.** The 2013 start (01A item 5) is fixable by a refetch. The label look-ahead turns out to be immaterial (section 3, item c). What remains is the survivorship gap: 78% coverage of S&P 500 members at the window start (01B item 21). That gap sits in exactly the 2015-2019 period that the July-2019 sub-test cannot see, and no refetch fixes it. So B ranks behind A for this seat, but B is acceptable under the data specification below. I would not block it.
3. **A's pre-2015 check is the cheapest honest data step on the table.** It uses data the evaluation window never touches, and it costs one frozen download plus data already on disk.
4. **My conditions on A:**
   - (a) SPMO's benchmark row is recomputed on the same code path, frequency and start date as the candidate, and written into an addendum before the run.
   - (b) The pre-2015 inputs are frozen to a dated file with their source vintage.
   - (c) T-bill accrual is stated explicitly (^IRX/252 per day), because the operator and skeptic seats note that paper cash may earn nothing.
   - (d) Results are also reported from 2018-01-02, clear of SPMO's stale prices.
5. **The mandate question is not a data question.** I keep my Round 1 view that it must come before deployment, not before research. That is why I vote A and not D. I take the operator's cost point (new ETF code path) as valid, but it is a build cost that arises only after a pass.

**Frozen data specification for A (proposed, to pre-register):**

| Input | Source | Window | Note |
|---|---|---|---|
| SPMO, MTUM, SPY adjusted close; ^IRX | `research/data/etfs.pkl` (on disk, frozen 2026-09-30) | 2015-10-12 to 2026-09-29 | First 63-day vol is on 2016-01-12. Hold 100% SPMO before then, or start both curves on 2016-01-12. Pick one now. |
| SPY, ^IRX pre-window | `research/data/round5_funds.pkl` (on disk) | 2002-07-01 to 2015-10-09 | The statistician's 1993 start needs a fetch of SPY from 1993-01-29. That is optional; 2002-2015 is on disk. |
| Momentum top decile, value-weighted, **daily** | Ken French library, "10 Portfolios Formed on Momentum" (Prior 12-2), daily file; free | 1927 to 2015-09 | Use the **daily** file so the 63-day vol estimator is the same rule. A monthly file would need a different estimator, which is a hidden knob. Freeze it with the CRSP vintage line and a file hash. |
| Signal timing | n/a | n/a | Vol at close t, trade at close t+1 (or at the fixed monthly date with a stated band). Never on the same close. |

## 2. Response to other members

| Member | Point | Agree / disagree | Why |
|---|---|---|---|
| researcher | Sector labels are on disk, so sector returns can be built without sector ETFs (Round 1 §2) | **Agree, and I concede part of my Round 1 objection** | My check this round (section 3, item c) remapped the 23 S&P 500 names that GICS moved in 2018 and 2023 to their pre-change sectors. The sector-residual top 20 kept 95-100% of its names (top 100: 97-98.5%), and its overlap with SPMO-style picks did not change (30-35%). The label look-ahead is real but immaterial to which names are picked. |
| researcher | #2 is "1-2 days, data mostly on disk" | Disagree | Prices start 2013-06-03 (01A item 5, V78). Either a refetch to 2012-10 or a later start is required, and either one is a stated choice. Equal-weighted sector returns are also built from a panel that covers only 78% of S&P 500 members in 2015 (01B item 21). The sector factor inherits the survivorship gap, while FF3 and SPY do not. |
| statistician | The window gap for #2 must be fixed by fetching earlier prices, not by shortening the window after the fact | Agree | Shortening is a knob. I add a fallback, fixed in advance, for when the refetch fails a reconciliation test: a later start (2016-06-30) with SPMO re-measured on the same start. A shorter window is not an acceptable fallback (section 3, Q4). |
| statistician | Pre-2015 check on SPY 1993-2015 and the French top-momentum decile | Agree, with a data correction | SPY on disk starts 2002-07, so 1993 is a fetch. The French decile must be the **daily** file, or the "63-day vol" rule cannot be applied as frozen. Both are free and point-in-time by construction. Count the check as a trial in `journey.yaml`, even though it is outside the window. |
| operator | A 36-month regression run on the 550-day live cache would fail silently; check how many members lack 36 months | Agree on the cache. **Answered:** the share is small | On disk, the share of priced PIT S&P 500 members with fewer than 36 monthly returns is 0.6-2.2% at every quarter-end from 2016-06 to 2026-06 (median 1.1%). That is well under the operator's 15% threshold. The caveat cuts the other way: before 2016-06, 100% fail, because disk data starts 2013-06. |
| operator | #2 "needs price data only" | Partly disagree | True for sector and market-only residuals. Not true for FF3, which adds a monthly external file with a publication lag. The French file on disk on 2026-10-01 ends at 2026-08. The live job must assert that the factor file covers month t−2 and abort loudly if it does not. |
| skeptic | #2 was "already tested twice and lost" | Disagree on the data | 01B item 14: variant 14 was a market-only residual inside the ~18-name agent engine, and the H1 factor test ran on **today's** (survivorship-biased) universe. A test on a look-ahead universe is not evidence either way for a point-in-time design. The skeptic's caution about re-testing with new knobs stands. |
| skeptic | Building #1/#4 before the mandate decision wastes the build | Partly agree | For #4, yes: do not fetch QUAL, USMV or VLUE until the user answers. For #1 the build is hours on data already on disk, and its result tells the user what an ETF answer would buy. That is information for the mandate question, not waste. |
| risk | Stock-level data cannot stress-test pre-2013; only overlays get an SPY proxy | Agree | Confirmed (V78). The same frozen SPY 2002-2015 file serves the risk seat's 2008 stress proxy and the statistician's mechanism check. Freeze it once and use it for both. |
| risk | Judge #1 against SPMO de-levered to the same vol | Agree | No new data needed (SPMO plus ^IRX on disk). Add it to the pre-registered output. |

## 3. Corrections accepted or disputed

**Accepted:**
- **01A item 5 / V78 (2013 start).** Accepted; I reported it.
- **01A item 6 / V79 (labels current).** Accepted. My measurement below shows it barely matters for #2.
- **01A item 7 (stale SPMO prices).** Accepted, including the refinement "from 2018: min 7.4%, median 17.1%".
- **01A item 8 / V71 (daily vs monthly).** Accepted. The verifier's 0.97 / 0.81 / 0.85 / 0.96 differ from mine by up to 0.02 only through the monthly risk-free convention, which proves the point: the convention must be written down.
- **01A item 12 (SPMO inception 2015-10-09, first price 2015-10-12; other ETF inceptions).** Accepted.
- **01B items 14, 21, 22.** Accepted.

**V73 (GrossProfit 37%, unverified).** Here is how to reproduce it:
- Fetch `data.sec.gov/api/xbrl/frames/us-gaap/{GrossProfit, Revenues, RevenueFromContractWithCustomerExcludingAssessedTax, CostOfRevenue, CostOfGoodsAndServicesSold}/USD/CY2019.json`.
- Join on CIK to the 508 PIT S&P 500 members of 2019-12-31 via `round6_cik.pkl`.
- Result: GrossProfit 37%; GrossProfit or revenue+cost 61%; Financials 19%.

It is a lower bound because calendar-year frames can miss non-calendar fiscal years. It matters only if #3 is ever built.

**New measurements this round** (read-only, signals and coverage only, no portfolio returns, so not trials):
- **(a) History length.** Share of priced PIT S&P 500 members with fewer than 36 monthly returns on disk: 2.2% (2016-06-30), 0.9% (2018-06), 1.3% (2020-06), 0.6% (2023-06), 1.4% (2026-06). Method: month-end closes from `round1_inputs.pkl`, cumulative count of non-null months, `by_index['sp500']`.
- **(b) French factor lag.** `research/data/french/F-F_Momentum_Factor.csv` ends at 202608 on 2026-10-01. That is a lag of about 1 month: at a month-t rebalance, factor month t−2 is available and t−1 is not.
- **(c) Sector-label look-ahead.** I ran a sector-plus-market residual with the researcher's settings (36 monthly returns ending t−1, EW sector return built from priced members, residuals summed over t−12..t−2 divided by their standard deviation, S&P 500, price ≥ $5, dv30 ≥ $20M) on 20 half-yearly dates from 2016-10 to 2026-04. I ran it twice: with today's labels, and with 23 names remapped to their pre-change GICS sectors.
  - Before 2018-09-28: GOOG, GOOGL, META and EA go to IT; CMCSA, DIS, FOX, FOXA, NWS, NWSA, OMC, NFLX and PSKY go to Consumer Discretionary; T, VZ and LUMN go to Telecom.
  - Before 2023-03-17: V, MA, PYPL, FIS, FISV, GPN and JKHY go to IT.
  - Top-20 overlap between the two runs: median 1.00 (pre-2023 median 0.95, minimum 0.90). Top-100: 0.985.
  - Overlap with the SPMO-style top 20 (mom 12-1 ÷ 252-day vol): 0.30 under both labelings.
  - Caveats: the remap is approximate and covers S&P 500 movers only. The 12 "Unknown" removed names and any S&P 400 movers are not remapped.
  - This also confirms V80's 35% figure at about 30%.

**Not disputed:** none of the addenda items bearing on this seat.

**Q4 answered: residual model and the 2013 start (exact specification I would freeze if B or #2 runs).**

| Item | Specification |
|---|---|
| Universe | PIT S&P 500 (`by_index['sp500']`), as in rounds 5-6. Not S&P 400: its CIK and coverage are weaker, and the round-5 comparison is S&P 500. Report a coverage-by-year table with the result. |
| Prices | Refetch daily adjusted closes and volume from **2012-01-03** for the same 1,146 tickers in `round1_inputs.pkl`, same loader, frozen as a new dated pickle. **Reconciliation gate:** on 2013-06-03 to 2026-09-29 the refetch must match the frozen panel within 0.5% on at least 99.9% of ticker-days (the REPORT §2 standard). Tickers that fail keep the frozen panel and are treated as having no pre-2013 history. |
| Fallback (fixed now) | If the refetch gives fewer than 90% of priced 2015-10 S&P 500 members 36 monthly returns at 2015-10-12, start the judged window at **2016-06-30** (36 months after 2013-06-03), with SPMO re-measured from the same date. Do not shorten to 24 months. |
| Eligibility | 36 non-missing monthly returns in the window, no imputation; price ≥ $5; dv30 ≥ $20M; round 5's jump filter (no daily return above +300% in 273 days), which catches CHRD-type splices. |
| Residual model | **First choice: market + FF3** (Blitz, Huij & Martens 2011 design): monthly excess returns on Mkt-RF, SMB, HML from the Ken French "Fama/French 3 Factors" monthly file, frozen with its CRSP vintage line and hash. FF3 is computed by the library from full CRSP data, so its factors do not inherit the 78% coverage gap. **Acceptable alternative: market + sector**, with labels remapped as in item (c), the remap table committed with the code, and the run labelled "approximate PIT labels". **Pick one before the run. The other is a second trial, not a robustness check.** |
| Timing | Regression window: the **36 months ending t−2**. Residual momentum: sum of residuals over t−12..t−2 divided by their standard deviation. Ending at t−2 rather than t−1 means the backtest uses only factor months that the live job will actually have (item b). This is a deviation from the published timing (assumption: the paper ends at t−1; to be checked against the paper before freezing), and it applies to the sector version too, for comparability. |
| Live | Load at least 40 months of prices. Assert that the cache's first date is at or before the requested start (operator, 01B item 20). Assert that the factor file covers t−2. Abort the run loudly if either fails. |

**Other tally questions, for this seat:**
- **Q2 (bar).** Whatever bar the council signs must state four things:
  - daily excess-return Sharpe through `evaluation.performance`, the project convention, with SPMO run through the identical code;
  - the start date per candidate (2016-01-12 for #1 with warm-up, or a stated hold-SPMO rule before it; 2016-06-30 for #2 if the fallback triggers);
  - a sensitivity row from 2018-01-02 (clear of stale SPMO prices);
  - drawdown at most 30% on every schedule. I defer to the statistician on the paired test.
- **Q3 (mandate).** Only before deployment for #1. Before any data fetch for #4.
- **Q5 (budget).** Two trials on the window plus the pre-2015 check, all counted. Data-construction choices (model, start, fallback) are fixed in the specification above, so they add no further trials.
- **Q6 (all fail).** Put hold-SPMO to the user. Disclose that SPMO's own 2015-17 record rests on stale prices, which barely affects monthly results but means its early daily statistics are approximate.

## 4. What would reverse this vote

- **To B:** the pre-2015 check on the frozen SPY 2002-2015 and French daily decile files shows no gain from the capped rule (the statistician's own threshold: less than 0.10 in either half of the decile history, or none on SPY). Then #1 is dead before it runs, and #2 under the specification above is the only remaining candidate with clean enough data. I would vote B with the FF3 model.
- **To C:** if the 2012 refetch fails the reconciliation gate and the fallback start also leaves under 85% of priced S&P 500 members eligible, I would rank #2 below do nothing. If A has also failed by then, I vote C.
- **To D:** none from this seat. If the user has already said no to ETFs before Round 2 closes, A becomes research the account can never trade, and I would vote B under the same specification.

## 5. Dissent to record

None. Option A was backed by three seats in Round 1, so this seat may not be in the minority. If the council chooses B, I ask that the recommendation carry this in full, not weakened: **#2 must be judged on a window where its survivorship gap is reported, not hidden.** In 2015-2017, 16-22% of PIT S&P 500 members have no price on disk. Those names are not missing at random: they left the index later, through acquisitions (often at a premium) and failures. No refetch from Yahoo recovers them. A #2 pass driven by 2015-2017 cannot be distinguished from this gap. A #2 result should therefore also be reported from 2018-01-02 (S&P 500 coverage about 85% in 2018 and rising to 97-98%: estimate, interpolated between the 84% (2017) and 88% (2019) yearly averages), and a pass that vanishes there should be treated as a fail.
