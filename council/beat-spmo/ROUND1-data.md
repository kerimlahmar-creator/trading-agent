# ROUND 1: Data manager (point-in-time data) (data)

**Dossier:** DOSSIER-01-beat-spmo.md. **Addenda read:** none (no ADDENDUM-01* file existed when this was written).
**Round 1, independent:** no other member's report was read before this one was written.

**Position:** Build #1 first, because it needs no new data and has no survivorship gap. #4 can come second, but only with an ETF list fixed by a written rule and with SPMO allowed in only from October 2016. #2 is acceptable with Fama-French or market-only residuals, never sector residuals. #5 and #3 should not be built first: today a "pass" from either could not be told apart from a data artifact.
**Confidence:** medium

## 1. Position and why

My ranking answers one question: if this candidate passes, how likely is the pass to be real rather than produced by the data? It is not a forecast of returns. Nobody has backtested any candidate, and this seat cannot estimate their edges.

| Rank | Option | Data on disk? | Point-in-time / survivorship risk | Build risk (data side) |
|---|---|---|---|---|
| 1 | #1 Vol-targeted SPMO | Yes: SPMO, ^IRX (`research/data/etfs.pkl`) | Very low. ETFs have no survivorship bias. The only rule is to compute vol at close t and trade at close t+1. | Hours |
| 2 | #4 Factor-ETF rotation (conditional) | 8 of 11 ETFs on disk. QUAL, USMV and VLUE must be fetched; all three launched before Oct 2014. | Low for prices. **High selection look-ahead:** the list was picked in 2026 (QQQ and SPMO are on it because we know they won). SPMO has no 12-month return until 2016-10-12. | Hours |
| 3 | #2 Residual momentum (conditional) | Prices yes. Factors no: Fama-French 3-factor data is free, and only the momentum factor is on disk. | Medium. Same survivorship gap as rounds 1-6 (about 22% of S&P 500 members are unpriced at the window start). Prices begin 2013-06-03, which is too late for a 36-month regression at 2015-10-12. | 1-2 days if FF3 or market-only; worse for sectors |
| 4 | Do nothing | n/a | None | None |
| 5 | #5 Earnings + price momentum | No | Timing data is clean in principle: EDGAR filings carry an `acceptanceDateTime`. The open problems are CIK mapping for about 700 S&P 400 names and removed names, 8-K item 2.02 coverage, and the before/after-close rule. | 3-5 days plus a positive control |
| 6 | #3 Quality-momentum | No | **Highest.** The frames API has no filing date and returns restated values. Gross profit is tagged for only 37% of S&P 500 members. The revenue tags changed in 2018. Financials, utilities and REITs are largely undefined. | Realistically 4-7 days |

Why:
1. **The seat's incentive is to avoid a silent artifact.** #1 and #4 use survivorship-free ETF prices. Every stock-picker (#2, #3, #5) inherits a measured coverage gap: at 2015-10-12 only 400 of 512 S&P 500 members (78%) and 71% of S&P 500+400 members have a price. The gap closes to about 98% by 2025, so it falls on the first half of the window, which is exactly where "beats SPMO" is hardest to show. Benchmarking a stock-picker on a universe that is short 22% of names against a fund that held all of them is not like for like. The REPORT judged the bias "roughly fair, if anything slightly optimistic". That is a judgement made from an equal-weight comparison, not a measurement for momentum portfolios.
2. **#1 is the only candidate whose whole input set is already frozen on disk and has been checked.** I reproduced F1, F2, F4 and F5 from `etfs.pkl` (method in section 3). Its build risk is close to zero. Its statistical weakness belongs to another seat: it differs from SPMO only when 63-day vol is above 18%, which happened on 38% of days in 12 episodes. Data can also make its test stronger for free. MTUM is on disk from 2013 and SPY from 2002, so the identical rule can be run on them as pre-registered controls without fetching anything.
3. **#4 is cheap but carries a look-ahead that no data fix can remove.** The ETF list itself is hindsight. I support #4 only if the list comes from a rule written before the run, for example "every iShares MSCI USA factor ETF launched before 2014-10 plus SPY". Any later edit to the list counts as a new trial.
4. **#2 is fine with factor residuals and not fine with sector residuals.** The published residual-momentum design (Blitz, Huij & Martens 2011) uses Fama-French 3-factor residuals, not the dossier's market-plus-sector regression. The sector route brings in today's Yahoo sector labels (not point-in-time GICS) and sector ETFs that start too late (XLRE 2015-10-07, XLC 2018-06-18).
5. **#3 and #5 are not wrong ideas. They are unready datasets.** I would back either one later, once a fundamentals or announcement-date panel has been built from timestamped sources and has passed a positive control (section 6). Until then, a win would be indistinguishable from a look-ahead.
6. **What the seat gains and loses:** ranking #1 first protects this seat from owning a new dataset. The honest cost is that #1 is the candidate least able to beat SPMO by much, because it is SPMO most of the time. I accept that trade. The seat would rather lose a small edge than certify a fake one.

## 2. Where the dossier is wrong, incomplete or mis-posed

1. **F1 to F5 check out.** I reproduced them: CAGR 19.12%, vol 20.40%, worst drawdown −30.95% at 2020-03-23, daily excess Sharpe 0.854, 63-day vol min/median/max 5.3%/15.5%/63.7%, and correlations MTUM 0.95, SPY 0.85, QQQ 0.83, RSP 0.73. F10 matches `journey/journey.yaml` (count 292, variance 0.0041). Its stated source ("memory") should read journey.yaml.
2. **F12 is incomplete. It omits the survivorship coverage gap.** Of 1,425 tickers that were S&P 500/400 members at any month-start from Oct 2015, 300 have no price at all. Coverage of S&P 500 members runs 78% (2015), 84% (2017), 88% (2019), 92% (2021), 96% (2023) and 98% (2025). Five removed tickers (AVB, EA, EQR, LEG, WBS) have **one day** of prices in `data/prices_removed.pkl` despite index tenure going back years. That pattern looks like a truncated fetch or a delisting, not a real one-day history (estimate). This gap applies to #2, #3 and #5 and not to #1 or #4, and the dossier never says so.
3. **#2 cannot start on 2015-10-12 with disk data.** All price panels start 2013-06-03. A 36-month regression window needs prices from 2012-10, so the first full signal falls around 2016-06. Each stock also needs its own 36 months. The dossier's "1-2 days" assumes no refetch. Shortening to 24 months is a knob change and counts as a trial.
4. **#2 as specified departs from the source paper.** The dossier says "market and its sector". The sector route faces sector ETFs that did not exist (XLRE from 2015-10-07, XLC from 2018-06-18, per web search) and sector labels on disk that are today's Yahoo classifications. GICS changed in 2016 (Real Estate split out), 2018 (Communication Services) and 2023, and none of that is point-in-time on disk. FF3 avoids all of this. One live caveat: the Ken French file on disk says it was built from the 202608 CRSP database, so factors lag by roughly one to two months. The live job would need a lag or ETF proxies, and that is a quiet staleness risk.
5. **#3 is badly under-scoped ("fundamentals from SEC EDGAR, 2-4 days").** I checked the free SEC frames API directly:
   - The frames records carry `accn, cik, entityName, loc, end, val` and **no filing date**. A frame returns the latest filed value for a period, which can be a restatement. Round 6 handled this by assuming lags (15 and 75 days) rather than observing them (`research/round6.py` docstring). That approach is tolerable for share counts and dangerous for profitability.
   - Revenue tags switched with ASC 606: `SalesRevenueNet` went from 2,085 filers in CY2015 to 1 in CY2019, and `RevenueFromContractWithCustomerExcludingAssessedTax` went from 32 to 3,052. A naive tag choice silently loses most firms in 2018.
   - Among the 508 S&P 500 members on 2019-12-31, `GrossProfit` (CY2019 frame) is present for 37%. GrossProfit or revenue+cost is present for 61%. Financials are at 19%, utilities 29%, REITs 32%.
   - The CIK map on disk (`round6_cik.pkl`, built from the S&P 500 list) covers 720 of 725 S&P 500 members but only 14 of about 700 S&P 400-only members.
   - The REPORT already records that the live quality screen was never backtested because free data lacked point-in-time fundamentals.
6. **#4: inception dates are fine. The real problems are SPMO and the list itself.** QUAL launched 2013-07-16, USMV 2011-10-18, VLUE 2013-04-16 and SIZE 2013-04-16 (web search over issuer and data-site pages; one search summary wrongly gave SIZE as 2011-10-18, so verify from the issuer fact sheet). All of them cover a 12-month lookback at Oct 2015. SPMO does not: its first price is 2015-10-12, so it cannot be ranked until 2016-10-12. The candidate list is chosen in hindsight (section 1, point 3).
7. **SPMO's own early price series is stale, and no fact mentions it.** Yahoo's SPMO close is unchanged from the previous day on 71% (2015), 81% (2016) and 54% (2017) of days, against under 1% from 2018. Its daily correlation with SPY was 0.20 in 2015-17 and 0.85 in 2021-26. 59% of 2015-17 month-ends carry a stale close. As a result, any backtest that trades SPMO (#1, #4) "at the close" in 2015-17 is filling at prices nobody traded. SPMO's daily vol in that period is understated (10.0% vs MTUM 11.6%). The impact on monthly metrics is small (estimate), but it should be stated.
8. **The bar does not fix how Sharpe is computed, and the choice matters more than the margin.** Over the same window, daily-based vs monthly-based excess Sharpe is SPMO 0.85 vs 0.96, MTUM 0.70 vs 0.80, SPY 0.75 vs 0.84, QQQ 0.84 vs 0.94. The frequency alone moves Sharpe by about 0.1, twice the proposed 0.05 margin. The bar must name the frequency, and the candidate and SPMO must run through the same code. This matters most for #1, which de-risks exactly in the high-vol periods where daily and monthly risk diverge.
9. **The table is missing a column for "data a live run depends on, and how it fails".** For example: #2 depends on French factor lags; #5 depends on EDGAR being reachable at 12:04 PT; #3 depends on a filing being parsed the day it lands. The operator seat will want this, and it belongs in the dossier.

## 3. Evidence

| Claim | Type | Source or method |
|---|---|---|
| SPMO CAGR 19.1%, vol 20.4%, worst DD −30.9% at 2020-03-23, daily Sharpe 0.854; 63-day vol min 5.3% (2017-01-13), median 15.5%, max 63.7% | fact | Recomputed from `research/data/etfs.pkl`, 2015-10-12 to 2026-09-29, excess over ^IRX/252 |
| Trials 292, variance 0.0041 | fact | `journey/journey.yaml` lines 19-21 |
| All stock price panels start 2013-06-03; SPMO's first price 2015-10-12 (also in `round5_funds.pkl`) | fact | `round1_inputs.pkl` close index; first valid index per column |
| S&P 500 member price coverage 78% (2015) to 98% (2025); S&P 500+400 71% to 96%; 300 of 1,425 ever-members unpriced | fact | Month-start sampling of `round1_inputs.pkl` membership (`by_index['sp500']`, union) vs non-null close |
| AVB, EA, EQR, LEG, WBS have 1 day of prices in `prices_removed.pkl` | fact | Non-null count per column |
| These one-day series reflect a fetch truncation or delisting, not reality | estimate | Index spans run for years; one price is implausible |
| CIK map covers 720/725 S&P 500 and 14/~700 S&P 400-only ever-members | fact | `round6_cik.pkl` keys vs `by_index` membership |
| Frames records have no filing-date field | fact | Live GET of `data.sec.gov/api/xbrl/frames/us-gaap/Assets/USD/CY2019Q4I.json` (keys: accn, cik, entityName, loc, end, val) |
| `SalesRevenueNet` filers 2,085 (CY2015) to 1 (CY2019); `RevenueFromContractWithCustomer...` 32 to 3,052 | fact | Same frames API, counts of `data` rows |
| GrossProfit present for 37% of 2019-12-31 S&P 500 members; GP or rev+cost 61%; financials 19% | estimate (lower bound) | Frames CY2019 joined to `round6_cik.pkl`. Calendar-year frames can miss non-calendar fiscal years, so true coverage via companyfacts is likely higher. |
| QUAL 2013-07-16, USMV 2011-10-18, VLUE 2013-04-16, SIZE 2013-04-16 inception | fact (secondary sources) | Web search (issuer and ETF-data pages); one conflicting SIZE summary noted |
| XLRE 2015-10-07, XLC 2018-06-18 inception | fact (secondary sources) | Web search |
| EDGAR submissions JSON carries `items` (e.g. "2.02") and `acceptanceDateTime` per filing | fact (secondary sources) | Web search of API documentation; not fetched directly |
| SPMO stale closes: zero-return days 71%/81%/54% in 2015/16/17; daily corr with SPY 0.20 (2015-17) vs 0.85 (2021-26) | fact | Computed from `etfs.pkl` |
| Daily vs monthly Sharpe gap about 0.1 for SPMO, MTUM, SPY, QQQ | fact | Computed from `etfs.pkl`, same window |
| SPMO 63-day vol above 18% on 38% of days, 12 entry episodes since 2016-01-12 | fact | Computed from `etfs.pkl` (a description of the signal input, not a backtest) |
| Ken French file built from 202608 CRSP | fact | Header of `research/data/french/F-F_Momentum_Factor.csv` |
| Residual momentum (Blitz, Huij & Martens 2011) uses FF3 residuals | assumption (recollection, not re-read) | Literature |
| The survivorship gap's net effect on a momentum stock-picker vs SPMO is unknown in sign | estimate | Missing names mix acquisitions (premiums) and failures (crashes); REPORT §8 calls it roughly fair |

## 4. Risks from this seat

- **#1:** low risk. Quiet failure modes: computing vol and trading on the same close (a look-ahead of one day), and fills at stale 2015-17 SPMO closes. The second is mostly moot, because exposure caps at 1.0 when vol is low. Also, the result rests on about 12 episodes, so one bad price in March 2020 or April 2025 could decide it. Those spike days should be spot-checked against a second source.
- **#4:** the quiet failure is selection look-ahead in the ETF list, which no code check will catch. A second quiet failure is splicing SPMO's index history (backfilled before launch) to fill 2014-15, which is a backtest inside a backtest. I will not accept that splice unless it is labelled.
- **#2:** the quiet failures are a silently shortened window (24 instead of 36 months) and using today's sectors as if they were point-in-time. Live, the French factors lag about a month, and a stale factor file produces plausible-looking, wrong residuals without raising any error.
- **#3:** the most dangerous option. Restated values and assumed filing lags put information into the ranking before it was public. The ASC 606 tag switch drops firms from the quality screen in 2018 without an error. Missing GP data for financials becomes an implicit sector bet. This is the failure that gets blamed on this seat.
- **#5:** filings accepted after 16:00 ET belong to the next trading day. Getting that wrong pulls one day of the announcement return into the signal, a classic look-ahead. Some firms announce earnings by press release before filing the 8-K, or file under item 7.01 or 8.01, so coverage holes are not random.
- **Do nothing:** no data risk. The open data defects (one-day removed-price series, SPMO staleness) still sit under every past and future result, and nothing fixes them.
- **All stock-pickers:** the 22% coverage gap at the window start is the quiet one. It lands in 2015-2019, the period the July-2019 sub-test excludes, so it can flatter or hurt the full-window result while the sub-test never sees it.

## 5. The cheapest decisive step

**Step (under 1 hour, read-only, no candidate backtest):** recompute SPMO's benchmark row under the exact rules the candidates will be judged by. That means daily vs monthly Sharpe, the window start forced by each candidate's warm-up (2016-01-12 for #1, 2016-10-12 for #4 with SPMO, about 2016-06 for #2 on disk data), and with and without 2015-17. Write the resulting SPMO targets into an addendum **before** any candidate is run.

This settles my biggest question: is the bar itself stable under data choices that have nothing to do with skill? **Decided now:** if SPMO's median Sharpe moves by 0.05 or more across these data-only choices (the daily/monthly result above already suggests it will, at about 0.1), the bar as written cannot detect a 0.05 edge. I would then rank do nothing above #2 as well, and support only #1 (as a pre-registered single trial) until the bar is fixed to one frequency and one start date.

For #3, the decisive step is a separate positive control. Build GP/A from `companyfacts` (which carries `filed` dates) for 20 named firms across sectors and fiscal-year ends, and compare with the 10-K figures. **Decided now:** if 19 of 20 match within 1% and on the right filing date, I move #3 from 6th to 3rd.

## 6. Conditions and red lines

I support a candidate only if all of these hold:
- Every input is frozen to a dated pickle before the first run, as rounds 5-6 did.
- Signals use only data timestamped on or before the decision close, and trades fill at the next close.
- Any window start other than 2015-10-12 is stated, and SPMO is re-measured on the same start.

Specific conditions:
- **#1:** one-day lag. Control runs on MTUM (from 2013) and SPY (from 2002) using the same pre-registered parameters, with no tuning on them.
- **#4:** ETF list fixed by a written rule before any run. SPMO enters the ranking only from 2016-10-12. No pre-launch index splice. QUAL, USMV and VLUE fetched as adjusted closes and frozen.
- **#2:** FF3 (or market-only) residuals from the Ken French library, frozen with their CRSP vintage. Either refetch prices back to 2012-10 or pre-register a 24-month window or a later start. No sector residuals unless point-in-time GICS is available.
- **#5:** 8-K item 2.02 dates with `acceptanceDateTime` handling (after 16:00 ET means the next trading day). A positive control against known earnings dates for at least 20 firms. CIKs for every priced member, not just the S&P 500.

Red lines:
- Fundamentals without observed filing dates. Frames-API values with assumed lags are not acceptable for a profitability screen.
- An ETF or index history that starts after its use date and is spliced without saying so.
- Any stock-picker result reported without its coverage-by-year table.

## 7. One line

Run #1 first because its data is complete, frozen and survivorship-free. Allow #4 and #2 only with a rule-fixed ETF list and factor (not sector) residuals. Keep #3 and #5 out until their data passes a positive control. Before any of it, fix how SPMO's own Sharpe is computed, because the data choices alone move it by more than the 0.05 margin.
