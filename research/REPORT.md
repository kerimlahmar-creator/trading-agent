# Momentum agent research report: Phase 2 (data) and Phase 3 (hypotheses and tests)

*Prepared 2026-09-30 for the Alpaca **paper-trading** agent in this folder. This is research on a simulated
strategy. It is not investment advice, and nothing here is a recommendation to buy or sell any security.*

---

## 1. Executive summary

**Main finding.** The agent's backtest (21% a year, Sharpe 0.85, 2015 to 2026) is inflated by look-ahead
bias. The backtest only trades stocks that are in the S&P 500/400 *today*, so in 2016 it could already
"see" which companies would later grow enough to join the index. 8 of the backtest's 15 biggest winners
(MRNA, TTMI, APP, SMCI, VRT, PLTR, LITE, ROIV) were bought **before they were index members**. When the
agent's own engine is rerun on a **point-in-time** universe (what it can actually trade live), results fall to:

| 2015-01 to 2026-09 | CAGR | Sharpe (excess of T-bills) | Max drawdown | Alpha vs SPY |
|---|---|---|---|---|
| Agent backtest as-is (biased universe) | 21.2% | 0.85 | -31% | +6.9%/yr (t = 1.6) |
| **Agent, point-in-time universe (honest)** | **9.1%** (8.7-11.9% depending on rebalance day) | **0.42** (0.41-0.55) | **-36%** | **-2.1%/yr (t = -0.5)** |
| SPY | 13.7% | 0.70 | -34% | — |
| Equal-weight point-in-time members | 11.4% | 0.55 | -41% | — |
| MTUM (iShares momentum ETF) | 15.3% | 0.69 | -34% | +1.9%/yr |
| SPMO (Invesco S&P 500 momentum ETF, from 2015-10) | 19.1% | 0.85 | -31% | +4.3%/yr |

**What the tests show.**
1. **The momentum signal is real but weak in this universe.** The agent's composite top quintile beat
   the equal-weight universe by +0.13%/month in 2014-2021 (t = 0.85) and +0.43%/month in 2022-2026
   (t = 1.29). That is the right sign, consistent with the literature, and not statistically significant.
2. **None of the agent's risk overlays reliably adds value.** Fixed stop-losses, the SPY 200-day regime
   switch, daily re-ranking, vol-targeting, 30 names and alternative signals (pure 12-1, risk-adjusted,
   residual) each come out *inside* the noise band created just by changing the rebalance day.
   Stops do reduce drawdowns (median -36% with stops vs -42% without) at roughly equal return.
   Tighter correlation limits made results *worse* in 10 of 10 runs: in momentum, the theme cluster is the premium.
3. **The strategy depends on the market regime.** On the honest universe it lagged SPY badly in
   2016-2020, a choppy, rotating market (2016: -2.6% vs +12.0%; 2020: -0.5% vs +18.3%). It won big in
   2024-2026, a strong single-theme (AI) trend (2024: +40.9% vs +24.9%; 2026 YTD: +36.6% vs +12.7%).
4. **Execution costs are probably underestimated** (one day of live data, so treat this as a warning).
   The agent buys with market orders in the thin opening auction. Its first live fills (2026-09-30)
   cost +0.34% versus the official open and +1.08% versus that day's close, which is the price the
   backtest assumes. The budget is 0.15%. In the data, momentum stocks earn their edge *overnight*
   and give some back *intraday* (winners minus universe: +0.63%/month overnight, t = 6.0;
   -0.46%/month intraday, t = -2.8).
5. **The live book is one concentrated AI bet.** 5 AI-hardware names (SNDK, MU, STX, DELL, AMD) are 25%
   of the weight but **59% of the risk**. With BE (AI power) the AI share is about 75%. The ex-ante beta
   is 1.37 and ex-ante volatility 25%.

**The literature agrees.** A 2019 practitioner test of an almost identical design fell from 20%+ CAGR to
under 8% once historical constituents were used. Academic work puts the current-constituent bias at up to
8%/yr. Ken French's US momentum factor has averaged +0.07%/month (t = 0.2) since 2016, after +0.82%/month in
1965-89. McLean & Pontiff find published anomalies lose 58% of their return after publication.

**Verdict.** The strategy has not been shown to beat simply holding SPY or a momentum ETF. The evidence
is consistent with a small positive momentum premium, roughly 1-3%/yr before costs. That is far too small
to support the mandate's goal of 30%/yr and beating SPY by 5 points. The paper experiment is worth
continuing, but only after fixing the backtest so future decisions rest on honest numbers, and with
SPMO/MTUM as the bar to beat. Prioritized changes are in section 9.

---

## 2. What the agent does (as of 2026-09-30)

| Piece | Rule (from `strategy.yaml`, `mandate.yaml`, `strategy.py`) |
|---|---|
| Universe | Today's S&P 500 + S&P 400 list (Wikipedia, cached in `data/universe.csv`), price >= $5, 30-day dollar volume >= $20M |
| Signal | score = 0.6·z(12-1 month return) + 0.4·z(6-1 month return), z-scores winsorized at ±3 |
| Filters | price > 200-day SMA; skip stocks up > 40% in the last month; >= 273 days of history |
| Selection | ~18 equal-weight names, buy if rank <= 40, hold while rank <= 75; sector cap 25%; max pairwise correlation 0.8 |
| Regime | if SPY < its 200-day SMA, max 60% invested |
| Stops | -20% from cost, -25% trailing from high, checked daily |
| Drawdown ladder | -15% review, -22% cut to 75% invested, -30% cut to 50% and halt new buys |
| Execution | runs after the close; DAY market orders, so they **fill at the next open**; backtest assumes the **next close** + 0.15% |
| Live state | 15 positions bought 2026-09-30, 76% invested, equity $99,293 (Alpaca paper) |

The signal is a textbook implementation of cross-sectional momentum (Jegadeesh & Titman 1993; Carhart 1997;
see section 4). The code is clean and deterministic, and the research copy of the engine reproduces
`backtest.py` to the cent (`research/engine.py`), so every number below uses the agent's own logic.

---

## 3. Phase 2: data and its quality

### 3.1 Sources
* **Prices:** Yahoo Finance daily OHLCV, split- and dividend-adjusted, 2013-06-03 to 2026-09-30, for 905 tickers
  (`research/fetch_data.py`). Opens were added so live open-auction fills can be tested.
* **Survivorship-free benchmarks:** SPY, QQQ, RSP (equal-weight S&P 500), IJH/MDY (S&P 400), MTUM, SPMO, ^IRX
  (13-week T-bill yield, the risk-free rate).
* **Point-in-time index membership:** rebuilt from S&P 500 and S&P 400 change tables on Wikipedia, which cite
  S&P Dow Jones Indices announcements (`research/pit_universe.py`). It covers 1,508 tickers that were members at
  any time since 2013. It was checked against known additions: TSLA 2020-12-21, SMCI 2024-03-18 and
  PLTR 2024-09-23 all match exactly. Yahoo still has prices for 243 of the 605 removed names; most of the rest
  were acquired or went bankrupt.

### 3.2 Audit results (`research/results/data_quality.md`)

| Check | Result | Severity |
|---|---|---|
| Coverage | 903/903 universe tickers have prices | OK |
| Interior gaps | 1 ticker, 1 day (FISV) | OK |
| Cached file vs fresh download | 0 of 2.5M ticker-days differ by > 0.5% | OK |
| Bad opens | 1 of 2.8M | OK |
| Stale prices (5+ unchanged closes) | 8 tickers (AMCR, FERG, SW, ALLY, CELH, HIMS, PR, TLN) | Low: around listings/corporate actions |
| Corrupted jumps | **CHRD +25,733% on 2020-11-20** (bankruptcy re-listing spliced to the old stock); OVV 2020-03-09 -72%/+34% (bad reverse-split adjustment) | **Medium**: a 12-1 signal on CHRD was garbage for a year. No filter catches this today |
| **Look-ahead / survivorship bias** | Equal-weighting today's members back to 2015 earns **16.4%/yr vs 10.3%** for RSP, the real equal-weight S&P 500 fund (**+6.1 pts/yr**). For the S&P 400, 22.2% vs 9.7% for IJH (+12.6 pts/yr, approximate because IJH is cap-weighted) | **Critical** |

**Why look-ahead bias hits momentum hardest.** A company joins the S&P 500 *because* its market value rose.
Backfilling today's list therefore plants future winners in the past universe, and a momentum rule
(buy what has been rising) is exactly the rule that finds them early. The backtest code acknowledges
the bias ("treat the output as an upper bound"), but it is not a few points. It is most of the result.

---

## 4. What the published evidence says

*Each paper was checked against its journal record (CrossRef), NBER/RePEc, an author-hosted copy or issuer
filings. Figures marked ✓ were re-computed for this report from Ken French's data library (CRSP, data through
August 2026). Items that could not be verified are listed at the end of the section.*

### 4.1 The momentum premium is real, but it has shrunk a lot
* **Jegadeesh & Titman (1993, *JF* 48:65-91):** buying 6-month winners and selling losers earned 0.95%/month
  (t = 3.07) in 1965-89. Their 2001 follow-up (*JF* 56:699-720) found 1.01%/month out of sample in 1990-97.
  Momentum loses money on average in January (-1.55%) and earns +1.48%/month in February-December.
* **Carhart (1997, *JF* 52:57-82):** a 12-1 momentum factor earned 0.82%/month (t = 4.46) in 1963-93.
* **Asness, Moskowitz & Pedersen (2013, *JF* 68:929-985):** among the ~350-680 *largest* US stocks, the closest
  analogue to S&P 500+400, top-minus-bottom third earned only 5.4%/yr (t = 2.08, Sharpe 0.33). Value is momentum's
  natural hedge (correlation about -0.5 to -0.65).
* **Asness, Frazzini, Israel & Moskowitz (2014, *JPM*):** about half of momentum's return comes from the long side,
  and it works in large caps (6.8%/yr) but less than in small caps (9.8%/yr). Fama & French (2012) also find
  spreads shrink as stocks get larger.
* **Decay.** McLean & Pontiff (2016, *JF* 71:5-32): across 97 published anomalies, returns are 58% lower after
  publication. Ken French's momentum factor (UMD) ✓: **+0.82%/month (t = 4.2) in 1965-89 → +0.36% (t = 1.5) in
  1994-2026 → +0.07% (t = 0.2) in 2016-Aug 2026**. It lost -12.2% in July 2026 and -5.7% in August 2026.
  The research pass also computed the long-only top-decile CAPM alpha at 0.54%/month (t = 5.2) since 1927 but only
  0.19%/month (t = 0.8, beta 1.12) since 2000.

> **For this agent:** the weak, insignificant premium found in H1 (+0.13 to +0.43%/month) is exactly what the
> modern US evidence predicts. The famous 1%/month figures come from 1965-1990, small caps and long-short portfolios.

### 4.2 Biased universes are the best-documented way momentum backtests mislead
* **Daniel, Sornette & Wohrmann (2009, *JPM* 36:121-130):** using today's constituents overstates returns by
  up to 8%/yr.
* **Harris (2019, Price Action Lab, practitioner study):** a near-identical design (S&P 500, top 10 by 12-month
  return, market 200-day filter, next-open fills) made **over 20% CAGR with current constituents and under 8%
  with historical constituents**, and the Sharpe ratio halved. This report's 21.2% → 9.1% reproduces that almost exactly.
* **Harvey, Liu & Zhu (2016, *RFS* 29:5-68):** given how many factors have been tried, a new one needs t > 3.
  **Bailey & López de Prado (2014, *JPM* 40:94-107):** the deflated Sharpe ratio, used in section 6.

### 4.3 How to build the signal
* **Skip the latest month:** short-term reversal is well documented (Jegadeesh 1990; Lehmann 1990). The agent does
  this. No study supports the specific "+40% in a month" exclusion, and test D here found no evidence either way.
* **Which look-back:** Novy-Marx (2012, *JFE* 103:429-453) finds momentum is driven by returns 12-7 months back,
  especially in large stocks. Goyal & Wahal (2015, *JFQA* 50:1237-1267) find no such pattern in 37 other countries
  and trace the US version to a reversal in month t-2. **The agent's 6-1 leg includes month t-2**, so a skip-2
  version is worth one more test.
* **Refinements with published support:**
  - 52-week-high proximity (George & Hwang 2004): 0.65%/month in regressions.
  - "Frog-in-the-pan" smooth momentum (Da, Gurun & Warachka 2014): 5.94% vs -2.07% over 6 months, continuous vs
    lumpy information.
  - Residual momentum (Blitz, Huij & Martens 2011): similar return at about 45% lower volatility.
  - Industry momentum (Moskowitz & Grinblatt 1999): 0.43%/month.

  In this universe none of them helped in 2014-2021. Residual, risk-adjusted and smooth momentum were slightly
  positive in 2022-2026. Each extra version tried is another "trial" that the deflated Sharpe has to account for.
* **Sector caps cost premium:** industry momentum drives much of stock momentum (Moskowitz & Grinblatt), and MTUM
  allows 53% in technology. This matches the finding in section 9 that correlation limits reduce returns.

### 4.4 Crashes, market-trend filters and volatility scaling
* **Daniel & Moskowitz (2016, *JFE* 122:221-247):** momentum crashes happen in "panic" states, when the market
  rebounds after a negative 24-month return and high volatility. 14 of the 15 worst months followed a negative
  two-year market. In March-May 2009, losers rose 163% while winners rose 8%. For a long-only book this shows up as
  **badly lagging the rebound**, and a "60% invested when SPY < 200-day" rule adds to that lag.
* **Cooper, Gutierrez & Hameed (2004, *JF* 59:1345-1365):** momentum earned 0.93%/month after up markets
  (36 months) and -0.37%/month after down markets.
* **Faber (2007/2013):** a 10-month moving-average rule on the S&P 500 (1901-2012) gave a similar return (10.2% vs
  9.3%) with half the maximum drawdown (42% vs 84%). **Zakamulin (2018):** once look-ahead bias is removed, moving-average
  timing is statistically indistinguishable from buy-and-hold. *No peer-reviewed test was found of a SPY-200-day
  overlay on a long-only momentum book.*
* **Barroso & Santa-Clara (2015, *JFE* 116:111-120):** scaling long-short momentum to constant volatility raised
  Sharpe from 0.53 to 0.97 and cut the worst month from -79% to -28% (1927-2011). Moreira & Muir (2017) find similar
  results. **Counterpoint:** Cederburg, O'Doherty, Wang & Yan (2020, *JFE* 138:95-117) find volatility management
  does not reliably help in real time across 103 strategies. This sample (one bear month) cannot settle the question.
  Portfolio vol-targeting at 20% did not help here.

### 4.5 Stop-losses
* **Kaminski & Lo (2014, *J. Financial Markets*):** if prices follow a random walk, a stop always lowers expected
  return. It can help only when returns trend.
* **Han, Zhou & Zhu (working paper, 2014/2016):** stops greatly reduce long-short momentum crashes, but mostly
  through the *losers* leg. On the long leg alone, a 15% stop gave no Sharpe gain (0.160 → 0.156).
* **Lo & Remorov (2017, *JFM*):** tight stops on individual stocks underperform after costs, with only a modest
  cut in downside risk. Dai et al. (2021): trailing stops lower average return and reduce downside risk.
* *No peer-reviewed comparison of fixed vs volatility-scaled stops was found.* The results here fit the literature:
  stops trim drawdowns and add no return.

### 4.6 Execution and costs
* **Lou, Polk & Skouras (2019, *JFE* 134:192-213):** momentum's alpha is earned overnight (0.98%/month, t = 3.84)
  with none intraday (-0.02%), 1993-2013. The opening auction is only 1-4% of daily volume. Our replication (H4)
  shows the same split, with a stronger intraday giveback.
* **Frazzini, Israel & Moskowitz (2015 draft):** real institutional trades cost 11.25 bps of market impact on
  average (10.25 bps for large caps). That supports the backtest's 15 bps, but not the 34 bps slippage seen at the open.
* **Novy-Marx & Velikov (2016, *RFS* 29:104-147):** value-weighted momentum earned 1.33%/month before costs and 0.68%
  after. A buy/hold band raised the net to 0.85%/month. **The agent's "enter at top-40, hold to top-75" band is the
  best-supported cost control in the literature.** Korajczyk & Sadka (2004): equal-weighted momentum is best before
  costs and worst after.

### 4.7 The real-world benchmarks
* **MTUM** (iShares, launched 2013-04-16, 0.15% fee): about 125 stocks scored on volatility-adjusted 12-1 and 6-1
  returns (50/50). This is close to the agent's signal. It weights by score × market cap, reviews quarterly and caps
  turnover. NAV return: 2024 +32.9%, 2025 +22.1%; technology was 53% at 2026-06-30.
* **SPMO** (Invesco, launched 2015-10-09, 0.13% fee): about 100 S&P 500 stocks ranked by volatility-adjusted 12-1
  momentum, weighted by score × market cap, rebalanced in March and September. 2024 +45.8%, 2025 +26.6%.
* The agent differs from these funds mainly in **breadth (18 vs 100-125 names), equal vs cap weighting, and its
  stops and regime overlays**. In the tests here, those are exactly the pieces that did not add value.

### 4.8 Quality and momentum
* Asness, Frazzini & Pedersen's "Quality minus junk" (*RAST* 2019) earns 66 bps/month (t = 11.2, US 1956-2012).
  Momentum's alpha survives controlling for quality. Novy-Marx & Velikov: value + momentum + profitability nets
  0.99%/month vs 0.51% for value + momentum.
* *No direct study was found showing that a profitability screen improves a long-only price-momentum book.* The
  agent's quality screen is reasonable but unproven, and it cannot be backtested with free data.

*Not verified: Novy-Marx's own table values; the size of Lehmann's effect; SPMO's exact weight caps; any fixed vs
volatility-scaled stop study; the cost of opening-auction fills; whether Han-Zhou-Zhu was published in a journal.*

---

## 5. Phase 3: hypotheses and tests

Every test uses month-end signals and next-month returns, or the agent's own engine. Development = 2014/15-2021,
holdout = 2022-2026-09. Note that the agent's author already looked at the 2022+ holdout when choosing v1,
so it is no longer a clean out-of-sample test. All t-statistics use Newey-West standard errors.

### H1. Does the agent's signal predict next-month returns in this universe? (`factor_tests.py`)

Top quintile minus equal-weight universe (what a long-only book can capture), per month:

| Signal | Dev 2014-21 | t | Holdout 2022-26 | t |
|---|---|---|---|---|
| **Agent composite (0.6 z12-1 + 0.4 z6-1)** | +0.13% | 0.85 | +0.43% | 1.29 |
| MOM 12-1 | +0.14% | 0.80 | +0.50% | 1.48 |
| MOM 6-1 | +0.28% | 1.72 | +0.21% | 0.68 |
| Risk-adjusted 12-1 | -0.02% | -0.12 | +0.43% | 1.48 |
| Residual (beta-adjusted) 12-1 | -0.01% | -0.03 | +0.40% | 1.51 |
| Smoothness (frog-in-the-pan) | -0.10% | -0.70 | +0.23% | 1.14 |
| 52-week-high proximity | -0.13% | -0.66 | -0.20% | -0.84 |
| Low volatility | -0.15% | -0.56 | -0.53% | -1.60 |

**Result: weakly supported.** Momentum has the right sign, about +0.25%/month (≈ 3%/yr) on average,
but no variant clears even t = 2. The multiple-testing hurdle suggested by Harvey, Liu & Zhu (2016) is t > 3.
Rank ICs (Spearman correlation of signal with next-month return) are about 0.00-0.02. The low-volatility
tilt the author rejected was indeed harmful here (Q5-Q1 -1.67%/month in the holdout, t = -2.24).
These spreads still carry some survivorship bias, so they are if anything optimistic.

### H2. Is the backtest robust to how the universe is built? (`strategy_tests.py`, `robustness.py`)

**Result: rejected.** See the table in section 1. The gap is not luck. Across 10 versions of the backtest
(rebalancing on trading day 1, 2, ..., 10 of each month), the biased version beats the honest one **10 times
out of 10**, by +0.40 Sharpe on average (paired t = 14). Top contributors in the biased run and whether they
were really in the index when first bought:

| Ticker | P&L biased run | P&L honest run | First buy | In index then? |
|---|---|---|---|---|
| MRNA | $90,042 | $19,958 | 2020-04-02 | **No** (joined S&P 500 2021-07-21) |
| TTMI | $67,820 | $2,863 | 2016-11-02 | **No** (joined S&P 400 2026-01-30, nine years later) |
| APP | $52,807 | -$1,480 | 2023-11-02 | **No** (joined S&P 500 2025-09-22) |
| SMCI | $49,849 | $11,083 | 2022-10-04 | **No** (joined S&P 400 2022-12-22) |
| VRT | $44,164 | -$5,037 | 2023-07-05 | **No** (joined S&P 500 2026-03-23) |
| PLTR | $37,663 | $14,239 | 2023-09-05 | **No** (joined S&P 500 2024-09-23) |
| WDC, CIEN, NVDA, ANF... | | | | Yes |

Total P&L on $100k: **$860,564 (biased) vs $178,987 (honest)**. Names that later *left* the index, which
the biased backtest never sees, cost the honest run $17,143.

> Caveat in the other direction: the live agent's universe (S&P 500+400) is narrower than the mandate's
> written universe (any US stock above $2B). PLTR, APP and MRNA *were* eligible under the mandate's rule
> before joining the S&P. A broader point-in-time universe might earn more momentum, since momentum is
> stronger in less-covered stocks, but testing that needs survivorship-free data on all US stocks
> (CRSP or similar) that isn't available here.

### H3. Do the risk overlays add value? (one change at a time, honest universe)

| Variant | CAGR | Sharpe | Max DD | Beats baseline, of 10 rebalance days (Sharpe) |
|---|---|---|---|---|
| Baseline (PIT) | 9.1% | 0.42 | -36.1% | — |
| No stop-losses | 9.4% | 0.41 | -49.6% | 5 |
| Volatility-scaled stops | 9.8% | 0.43 | -46.8% | 6 |
| Wider fixed stops 30%/35% | 9.2% | 0.41 | -49.7% | — |
| No SPY regime filter | 11.1% | 0.49 | -38.7% | 5 |
| Portfolio vol target 20% | 8.0% | 0.39 | -36.7% | — |
| Daily re-ranking | 9.5% | 0.44 | -37.8% | — (turnover 236% → 370%/yr) |
| 30 positions | 8.0% | 0.39 | -35.8% | — |
| S&P 500 only (medians of 10 runs) | 9.4% | 0.46 | -28.4% | 4 |
| Costs 50 bps/side | 9.5% | 0.43 | -41.3% | — |

**Result: no overlay is distinguishable from noise.** Rebalance timing alone moves CAGR between 8.7% and
11.9% and Sharpe between 0.41 and 0.55. The two overlays with a real, repeatable effect:

* **Stops cut drawdowns but sell at bad prices.** Stocks the agent stop-lossed went on to beat the universe by
  +4.8% over the next 3 months (t = 1.9, n = 89). Stocks sold for breaking the 200-day average beat it by
  +3.9% (t = 1.8). Short-horizon mean reversion makes these exits expensive, and the stops pay for themselves
  only through lower drawdowns (median -36% vs -42%).
* **Fixed-% stops are miscalibrated for high-volatility names.** For a stock with annual volatility σ, the
  chance of touching a -20% stop within T = 0.25 years even with zero expected return is (first-passage
  probability of a Brownian motion with drift ν = μ - σ²/2):

  P = Φ((-b - νT)/(σ√T)) + e^(-2νb/σ²) · Φ((-b + νT)/(σ√T)),  with b = -ln(0.8) = 0.223.

  At σ = 115% (SNDK, BE) that is **77%**. At σ = 40% (DINO, ATI) it is about 30%. The same rule acts like a
  coin-flip exit for one stock and a real risk limit for another.

### H4. Are the execution assumptions realistic?

Average monthly log return of stocks after month-end ranking, split at the open:

| Group | Overnight (close → open) | Intraday (open → close) |
|---|---|---|
| Top quintile (winners) | **+1.40%** (t = 4.1) | **-0.43%** (t = -1.5) |
| All eligible | +0.76% (t = 2.6) | +0.03% (t = 0.1) |
| Winners minus all | **+0.63%** (t = 6.0) | **-0.46%** (t = -2.8) |

This matches Lou, Polk & Skouras (2019): the momentum premium is earned overnight. Here, unlike their
1993-2013 sample, winners also give some of it back intraday. In theory, open vs close timing roughly nets
out for a monthly strategy: buying at the open forgoes one night's drift and selling at the open picks one up.
The practical issue is **slippage in a thin opening auction**, which is only 1-4% of daily volume. Live evidence
from the first fills (2026-09-30, 15 buys):

| Fill compared with | Average |
|---|---|
| Signal close (what the report labels "cost") | +0.85% |
| The official opening print | **+0.34%** (slippage beyond the open) |
| That day's close (the price the backtest fills at) | **+1.08%** |

That is one day and very noisy, but it is 7 times the 0.15% the backtest budgets. The live report currently
compares fills with the *previous* close and labels the overnight gap as "cost". That mixes up market
movement with execution cost. The right yardstick is the backtest's own fill price, the next close.

### H5. Is the SPMO advantage momentum or size? (`decompose_spmo.py`)

| 2015-10 to 2026-09 | CAGR | Sharpe |
|---|---|---|
| SPMO actual (cap-weighted momentum, about 100 names, rebalanced twice a year) | 19.1% | 0.86 |
| SPMO-like rule, **equal-weighted** 50 names, point-in-time S&P 500 | 12.3% | 0.64 |
| SPY | 14.8% | 0.75 |
| RSP (equal-weight S&P 500) | 11.3% | 0.56 |

Momentum selection added **+4.3 pts/yr in cap-weighted form** (SPMO vs SPY) but only **+1.0 pt/yr in
equal-weighted form** (12.3% vs RSP's 11.3%). The difference is **size**. The decade's momentum winners were
mostly mega caps that carry large weights in a cap-weighted index, and mega caps beat everything else anyway
(SPY vs RSP, +3.5 pts/yr). SPMO's 6.8-point lead over the equal-weighted version is therefore mainly its cap
weighting. An equal-weighted, mid-cap-heavy design like the agent's captured the small part of the effect and
fought the size headwind the whole time. Notably, even the simple 50-name, semiannual, no-stop rule (12.3%)
beat the agent's more elaborate honest version (≈ 9-10%).

---

## 6. The statistics: is any of this distinguishable from luck?

**Sharpe ratio and its standard error.** With daily excess returns r_t over T-bills,
SR = mean(r)/sd(r) × √252. Its standard error, accounting for fat tails (Lo 2002; Mertens 2002), is

SE(SR) = √[(1 - γ₃·SR + (γ₄ - 1)/4 · SR²)/(n - 1)]

where SR is per-period, γ₃ is skewness and γ₄ kurtosis.

| Run | Sharpe ± 1 SE | t | Deflated Sharpe probability | Info ratio vs SPY | Info ratio vs EW members |
|---|---|---|---|---|---|
| Agent as-is (biased) | 0.85 ± 0.30 | 2.85 | 0.98 | 0.41 (t = 1.4) | 0.25 (t = 0.9) |
| **Agent, honest universe** | **0.42 ± 0.29** | 1.44 | **0.73** | **-0.21** | **-0.10** |
| Honest + open fills | 0.47 ± 0.29 | 1.58 | 0.77 | -0.15 | -0.04 |

**Deflated Sharpe ratio** (Bailey & López de Prado 2014) adjusts for having tried many variants. With N = 32
trials (16 here and 16 run earlier by the author) and cross-trial Sharpe variance V = 0.014, the Sharpe ratio
expected from the luckiest of N skill-less variants is

SR₀ = √V · [(1 - γ)·Φ⁻¹(1 - 1/N) + γ·Φ⁻¹(1 - 1/(N·e))],  γ ≈ 0.5772 (Euler-Mascheroni constant)

and DSR = Φ((SR - SR₀)/SE). The honest strategy has a 73% probability of a positive true Sharpe ratio
after this deflation. That is not significant at any conventional level. N = 32 is a floor: the later
robustness, risk-control and SPMO runs add more trials and would deflate it further. More importantly,
its excess return over SPY is **negative**.

**How long until you would know?** To show an information ratio IR is real at t = 2 takes about
(2/IR)² years of data. The biased backtest's IR vs SPY of 0.41-0.46 (daily vs monthly estimate) would
need about 19-24 years. The honest
IR is ≤ 0, which no amount of time confirms. **The mandate's grading window (rolling 12 months, beat SPY by
5 pts) cannot separate skill from luck.** With the honest active return (-3.8%/yr) and tracking error
(14%/yr), the strategy would still clear "SPY + 5 pts" in about 26% of years purely by chance. In the honest
backtest it did so in 21% of rolling 12-month windows.

**The 30%/yr target.** Using the honest estimates (arithmetic mean 11.0%, volatility 21.0%) and a
lognormal model, P(one year ≥ +30%) = 1 - Φ((ln 1.30 - (μ - σ²/2))/σ) ≈ **20%**. Sustaining 30% at 21%
volatility would require a Sharpe ratio of about (0.30 - 0.04)/0.21 ≈ 1.2 for years on end. That is
rare even among professional funds, and nothing in the evidence suggests this strategy has it.

---

## 7. The live portfolio and today's market

### 7.1 Risk audit of the 15 positions (`current_portfolio.py`)

| | Value |
|---|---|
| Ex-ante volatility (1-year covariance) | **25.4%**, vs 13.0% for SPY over the past year |
| Beta to SPY | **1.37** |
| Average pairwise correlation | 0.16 overall, **0.49 inside the 5 AI-hardware names** (MU/SNDK 0.78, SNDK/STX 0.70) |
| 1-day 95% VaR / expected shortfall (backcast) | 2.4% / 3.1% |

| Theme | Names | Weight | Share of risk |
|---|---|---|---|
| AI hardware (memory, storage, compute) | SNDK, MU, STX, DELL, AMD | 25.0% | **59.4%** |
| AI power | BE | 5.0% | 15.5% |
| Managed care | HUM, CNC | 10.6% | 4.7% |
| Other health care | HAE, CORT, ILMN | 14.5% | 8.7% |
| Other | ATI, DINO, ROKU, SN | 21.1% | 11.6% |

Risk contribution of name i = wᵢ(Σw)ᵢ / (w'Σw), using 1-year daily covariance Σ. The 25% sector cap is
working as written: IT is exactly at 25%. But a sector cap cannot stop a *theme* from dominating. Bloom
Energy is classed as Industrials, yet it trades on the same AI-capex story as the IT memory and storage names.

**Replaying past stress periods on today's weights:**

| Period | Book | SPY | MTUM | Worst holdings |
|---|---|---|---|---|
| 2026-06-22 → 07-29 (AI/memory selloff) | -5.7% | -2.0% | -18.0% | SNDK -55%, BE -53%, MU -39%, STX -30%, AMD -22% |
| 2025-02-19 → 04-08 (S&P -18.9%) | -19.8% | -18.8% | -20.9% | SN -41%, ROKU -40%, DELL -40%, MU -37% |
| 2025-04-03 (tariff shock day) | -8.1% | -4.9% | | |
| 2025-01-27 (DeepSeek day) | -2.8% | -1.4% | | |

The July replay looks mild only because the health-care and other holdings rallied while AI fell. That is
partly circular: HUM, CNC, HAE and ILMN are in today's book *because* they rallied through that rotation.
Read this as "the non-AI half has recently moved against the AI half", not as proof of reliable diversification.

Several holdings are very stretched: SNDK +1,280% over 12-1 months, MU +486%, DELL 86% above its 200-day
average. The data offers no evidence that being extended predicts *worse* returns. Inside the top quintile,
stocks more extended above their 200-day average did *better* (+0.51%/month vs EW, t = 2.2). That
comparison is the one most contaminated by survivorship bias, though, because extended stocks that later
collapsed are exactly the ones dropped from the index.

### 7.2 Market state (data)

* SPY 762.63: +6.5% above its 200-day average and 1.7% below its high. The regime filter reads **risk-on**.
  21-day realized volatility is 10.8% (41st percentile since 2013).
* **Breadth is narrow:** only **40%** of universe stocks are above their 200-day average (13th percentile
  since 2014; median 63%). The index is near highs while most stocks are not, so leadership is concentrated.
* **Momentum is stretched:** the momentum gap (90th minus 10th percentile of 12-1 returns) is 85%, the
  86th percentile. The median top-20 momentum stock is up 190% (84th percentile). In this sample the gap
  did *not* predict momentum returns (slope t = -0.65), so this describes conditions rather than serving as
  a timing signal.

### 7.3 Macro and market context (sourced; gathered 2026-09-30)

Facts below come from a separate research pass, with the source and date linked. Figures marked ✓ were
re-computed from this project's own price data and match.

**Macro: inflation and rates are moving the wrong way for long-duration, high-beta stocks.**
* The Fed **raised** rates 25 bp to 3.75-4.00% on 2026-09-16, its first hike since 2023. The median
  projection implies one more hike in 2026 ([Fed statement](https://www.federalreserve.gov/newsevents/pressreleases/monetary20260916a.htm),
  [projections](https://www.federalreserve.gov/monetarypolicy/fomcprojtabl20260916.htm)).
  After the softer-than-expected August PCE report, futures put the odds of an October 28 hike at about 37%.
* Headline CPI is 3.4% y/y; gasoline is +27% y/y after the US-Iran conflict that began 2026-02-28
  ([BLS, 2026-09-11](https://www.bls.gov/news.release/cpi.nr0.htm)). August PCE: 3.4% headline, 3.0% core
  ([BEA, 2026-09-30](https://www.bea.gov/news/2026/personal-income-and-outlays-august-2026)). Brent is about $98.
* The **10-year Treasury yield closed at 5.26% on 2026-09-29, its highest since June 2007**, up 51 bp in September
  ([FRED DGS10](https://fred.stlouisfed.org/series/DGS10)). The 13-week T-bill is 4.03% ✓, so the curve is
  positively sloped and not inverted.
* Growth is solid, with no classic recession signal. Q2 GDP was 2.2%, unemployment 4.1% and August payrolls
  +162k ([BEA](https://www.bea.gov/news/2026/gdp-third-estimate-industries-corporate-profits-state-gdp-and-state-personal-income-2nd),
  [BLS](https://www.bls.gov/news.release/empsit.nr0.htm)).

**Equities: index near highs, expensive, narrow.**
* The S&P 500 closed at 7,651.54, 1.9% below its 2026-08-13 record. SPY total return is +12.7% YTD ✓.
* September was extremely narrow: SPY -0.3% vs **RSP (equal weight) -4.8%** ✓ and IWM -5.2% ✓. Tech was the only real gainer.
* Valuation: forward P/E 19.2 ([FactSet, 2026-09-25](https://advantage.factset.com/hubfs/Website/Resources%20Section/Research%20Desk/Earnings%20Insight/EarningsInsight_092526.pdf)).
  Shiller CAPE is 41.0, against a record of 44.2 in December 1999 ([multpl](https://www.multpl.com/shiller-pe)).
  The forward earnings yield is 1/19.2 = **5.2%, about equal to the 10-year yield (5.26%)**. On this crude
  "Fed model" view, stocks currently offer almost no premium over Treasuries.
* The top 10 stocks are about 41% of the S&P 500 (third-party estimate). Micron (#8) and AMD (#10) are among them.

**The AI/memory trade: fundamentals still accelerating, and the stocks have already shown how fast they fall.**
* Micron's fiscal Q4, reported after the close on 2026-09-30: revenue **$54.2B** (vs $11.3B a year ago),
  non-GAAP gross margin **87%**, and EPS $33.42 vs $31.61 consensus. It guided next quarter to $61.5B ± 1.5B vs
  about $56.8B consensus, said more than 75% of fiscal 2027 supply is under agreement, and raised capex
  ([SEC 8-K](https://www.sec.gov/Archives/edgar/data/0000723125/000072312526000018/a2026q4ex991-pressrelease.htm)).
  The after-hours reaction was flat, so it was unresolved when this was written.
* TrendForce expects Q4 contract-price increases to **slow**: DRAM +10-15% and NAND +15-20%
  ([TrendForce, 2026-09-30](https://www.trendforce.com/presscenter/news/20260930-13258.html)). New capacity is
  coming from Micron and from China's CXMT, which raised $8.6B in a July IPO. Memory price growth looks past its peak.
* **July 2026 already shows what a reversal in this cluster looks like.** From June highs to 2026-07-29:
  SNDK -56.5%, BE -52.7%, MU -39.1%, STX -31.8%, AMD -26.1% ✓. These are five of the agent's 15 current holdings.
  J.P. Morgan Asset Management (2026-08-07) flagged an "elevated risk of a momentum crash" with dispersion at
  historic highs ([JPMAM](https://am.jpmorgan.com/us/en/asset-management/institutional/insights/portfolio-insights/asset-class-views/factor/)).
* The momentum factor is having a strong year: MTUM +27.3% YTD ✓ and SPMO +27.8% YTD ✓, with a mid-year
  drawdown of 16-18% (June 22 to July 29).

**Holding-specific facts the momentum score cannot see:**

| Holding | Event | Why it matters |
|---|---|---|
| **ROKU** | Being acquired by Fox ($96 cash + 0.9693 FOXA per share); DOJ second request in September ([8-K](https://www.sec.gov/Archives/edgar/data/0001428439/000114036126025115/ef20076172_ex99-1.htm)) | **Not a momentum position. It is merger arbitrage**: about 3% upside to the deal value against a large drop if the deal breaks. Its 60-day volatility fell from 57% to 14% ✓, the signature of a pinned takeover target |
| HUM, CNC | CMS 2027 Medicare Advantage Star Ratings due early October; CNC reports Oct 27 | Binary regulatory event for 10.6% of the book |
| SNDK, DINO, CNC | Earnings Oct 29, Oct 28, Oct 27 (confirmed) | SNDK is the highest-volatility holding (115%) |
| CORT | FDA decision on relacorilant due Dec 17 | Binary event |
| ILMN, BE | Joined the S&P 500 on 2026-09-21 | Part of the recent run-up was index-inclusion buying |
| DINO | Refiner (beta about 0) | An Iran deal and falling oil would hurt it while helping the rest of the book |

**Scheduled risk dates:** Oct 2 jobs report · Oct 14 CPI · **Oct 27-28 FOMC** · Oct 29 GDP/PCE and SNDK earnings ·
**Nov 3 midterms** · late November MSCI momentum rebalance · Dec 8-9 FOMC · Dec 11 government-funding deadline.

### 7.4 What the market context means for this strategy

* **Momentum is "working", and the agent is fully exposed to it.** The live book's 60-day correlation with
  MTUM is 0.92 ✓ and its beta to SPY is 1.2-1.4. Fully invested, its volatility would be about 33%, three times SPY's
  recent 11%. In practice it is a leveraged version of the momentum factor, concentrated in one theme.
* **The crash pattern in the literature is not the main risk today. A theme reversal is.** Daniel & Moskowitz
  momentum crashes happen when a market rebounds sharply after a bear market. Today SPY is near highs with low
  realized volatility, so that setup is absent. The live risk is a repeat of July 2026 or January 2025: a sudden
  reversal in one crowded theme (AI hardware), with rates at 2007 highs and thin equity risk premia as the
  likely trigger. Sector caps do not control this. Theme or correlation-cluster caps would.
* **A narrow market helps momentum until it doesn't.** Momentum's 2024-2026 gains came from the same narrow
  leadership that left 60% of stocks below their 200-day average. If leadership broadens into rotation,
  which is what happened in 2016-2020 when the honest backtest badly lagged, the strategy's edge historically
  disappears.

---

## 8. Limitations

* **Residual survivorship.** 362 removed names (mostly acquired or bankrupt) have no Yahoo prices.
  Acquisitions usually happen at a premium, so missing them biases the honest test down a little.
  Bankruptcies bias it up. The equal-weight point-in-time index (11.4%) is close to RSP (10.3%), which
  suggests the honest universe is roughly fair, if anything slightly optimistic.
* **One decade, one country, no 2008.** The sample has no prolonged bear market (just 1 month with a negative
  trailing 24-month SPY return), so it **cannot** test the conditions in which momentum historically crashed
  (Daniel & Moskowitz 2016) or the regime filter's main purpose. Its 2014-2026 verdict on the regime filter
  should not be read as a verdict for all regimes.
* **Quality screen untested.** Free data has no point-in-time fundamentals, so the live profitability /
  free-cash-flow / leverage screen is not in any backtest.
* **18-stock portfolios are noisy.** Rebalance timing alone moves CAGR ±1.5 pts. Differences between variants
  smaller than that are not evidence.
* **Taxes are ignored** (the account is taxable; turnover is about 240%/yr, nearly all short-term gains).
* **Membership reconstruction is not perfect.** Wikipedia's change tables miss some events. Spot checks found
  ILMN's 2024 move from the S&P 500 to the S&P 400 missing, and old vs new SanDisk share the SNDK ticker.
  Because the test uses the *union* of the two indexes, and a stock needs 273 days of prices to be eligible,
  neither error changes which stocks were tradable.

---

## 9. Recommendations for the agent (prioritized)

**Update 2026-09-30: the P0 items are implemented** (point-in-time backtests by default, grading against
SPY/SPMO/MTUM with Sharpe standard errors and the deflated Sharpe ratio, real execution-cost measurement,
monthly universe refresh and a bad-data guard). Every change and its evidence is logged in
`journey/journey.yaml` and shown on the Momentum Agent Journey dashboard (`journey.py` rebuilds it).
P1 and P2 below are still open decisions.

### P0. Make the evidence honest (no change to trading behavior)
1. **Backtest on a point-in-time universe.** Move `research/pit_universe.py` into `data.py`/`backtest.py`/`walkforward.py`
   and re-run every past comparison on it. The variant choices in `strategy.yaml` (raw vs risk-adjusted, low-vol
   weight, inverse-vol rejected) were all made on the biased universe, where the biased version wins 10/10.
   *Rationale: H2. Without this, every future tuning decision optimizes the bias.*
2. **Grade the agent against SPMO and MTUM as well as SPY,** over 3+ years, using the Sharpe standard error and
   deflated Sharpe from section 6 instead of a rolling-12-month "SPY + 5 pts" test.
   *Rationale: about (2/IR)² years are needed to tell skill from luck. SPMO and MTUM are real, investable
   versions of the same idea and beat the honest backtest.*
3. **Fix the cost metric in the daily report.** Compare fills with the **next close** (the backtest's assumption)
   and with the **official open** (true slippage), not with the prior close.
   *Rationale: H4. Today's "+0.85% cost" is mostly the overnight market move. The real shortfall versus the backtest was +1.08%.*
4. **Data hygiene.** Refresh `universe.csv` monthly. It is cached, so the live agent drifts from the real index:
   ILMN, BE and CORT all changed index on 2026-09-21. Reject any price series with a daily jump above +300% or a
   price under $1 inside the lookback (CHRD).

### P1. Risk changes the evidence supports (they change behavior; your call)
5. **Don't extend the daily re-ranking override** (it expires 2026-10-03). On the honest universe it raised turnover from
   236% to 370% a year with no benefit.
6. **Exclude pending takeover targets** (today: ROKU). Add them to `universe.exclude.tickers`, or add a rule such as
   "60-day volatility < 40% of 1-year volatility → ineligible". The `max_1m_return` filter only catches the first month after an announcement.
7. **If you want less risk, size by volatility; don't tighten the correlation filter.** On the honest universe
   (10 rebalance offsets each):

   | Change | CAGR | Sharpe | Vol | Max DD | Worst month |
   |---|---|---|---|---|---|
   | Baseline (corr limit 0.80, equal weight) | 9.7% | 0.45 | 21.0% | -35.8% | -15.4% |
   | Corr limit 0.65 | 8.1% | 0.39 (worse 10/10) | 20.3% | -36.4% | -14.9% |
   | Corr limit 0.50 | 5.9% | 0.29 (worse 10/10) | 18.6% | -41.2% | -15.4% |
   | **Inverse-volatility sizing** | 7.9% | 0.43 | **16.1%** | **-31.2%** | **-11.8%** |

   In momentum, the theme cluster *is* where the premium is. Filtering correlated names cuts return without cutting
   drawdowns. Inverse-vol sizing gives up return roughly in proportion to the risk removed (Sharpe about unchanged) and
   brings the drawdown near the mandate's 30% hard limit. It also stops 115%-volatility names from carrying the same
   weight as 40%-volatility names, which is the root of the 77% stop-out problem.
8. **Keep the stop-losses, but understand what they do.** They do not add return; stopped stocks went on to
   outperform. They do cut the median max drawdown from about -42% to -36%. Dropping them is not supported while
   the mandate has a 30% hard limit.
9. **Measure execution properly, then cut slippage.** The first fills slipped 34 bp past the official opening price.
   Track slippage versus the open and versus the close for a month (item 3). Then test market-on-close or limit orders,
   for example deciding about 15:45 ET on live prices. Check first whether Alpaca accepts market-on-close for
   fractional/notional orders; if not, use whole shares. Winners' negative intraday drift (t = -2.8) slightly favors
   buying near the close.
10. **Signal tweaks worth one test each, counted as trials:** skip months t-1 *and* t-2 in the 6-month leg (Goyal & Wahal);
    a volatility-adjusted score like MTUM's. No signal variant here beat the current composite on the honest universe.

### What the agent already gets right (keep)
* A 12-1 / 6-1 look-back that skips the latest month, squarely inside the documented window (Jegadeesh & Titman; Jegadeesh 1990).
* The enter-at-top-40 / hold-to-top-75 band, the best-supported cost control (Novy-Marx & Velikov).
* No low-volatility tilt (confirmed harmful here).
* Strong engineering: paper-only key check, kill switch, order/exposure caps, deterministic decisions,
  a logged rationale for every trade, and a backtest that already warned about survivorship bias.

### P2. Strategy questions (need your decision)
11. **Reset the mandate's return goals.** The honest estimate (≈ 9-11% CAGR, Sharpe ≈ 0.45, -36% max drawdown) gives about
    a 20% chance of a +30% year. "SPY + 5 pts" would be hit about 1 year in 4 by chance alone.
12. **Decide what the agent is for.** Over the past decade momentum paid mainly among the *largest* stocks: +4.3 pts/yr
    cap-weighted vs +1.0 equal-weighted (H5). The agent equal-weights a mid-cap-heavy universe, so it has been
    positioned against the part of the effect that worked. The evidence favors one of two designs:
    (a) **Benchmark-relative:** a cap-tilted, broad momentum book that tracks SPMO's construction, judged on whether the agent adds anything on top of it; or
    (b) **Keep the concentrated 18-name satellite** as an explicit high-volatility experiment, with the expectations in item 11.
    In the honest data, a simple 50-name, twice-yearly, no-stop momentum rule (12.3%) beat the elaborate 18-name rule (≈ 9.5%).
13. **The universe definition.** The mandate says "any US stock over $2B", but the agent trades only S&P members. A
    broader universe would have legitimately held PLTR, APP and MRNA before their index adds. Testing that needs
    survivorship-free data on all US stocks (e.g., CRSP via a university or a paid vendor).

---

## 10. Conclusion

**On the strategy.** The agent is a careful, well-engineered implementation of a real, published effect, but
its headline backtest is not evidence of an edge. The jump from about 9% to 21% a year comes from the
universe knowing the future. A 2019 practitioner study found the same collapse (20%+ → under 8%) in an
almost identical design. Measured honestly, the strategy earned about 9-11% a year with a Sharpe ratio near
0.45, a -36% worst drawdown and no statistically detectable alpha against SPY or the equal-weight universe.
That is in line with the US momentum factor's flat decade (+0.07%/month since 2016). None of the eleven
overlays and signal variants tested reliably improves it. The ones that lower risk (stops, inverse-vol sizing)
also lower return, and correlation limits make it worse. The strategy is best understood as a **regime bet**:
it does well when one theme leads a narrow market (2024-2026) and lags when leadership rotates (2016-2020).

**On the market.** Conditions today are the kind momentum thrives in, and also the kind in which it breaks.
The S&P 500 is 2% below a record while only 40% of stocks are above their 200-day average. September was SPY
-0.3% against equal-weight -4.8%. Momentum dispersion is at the 86th percentile. AI-hardware fundamentals are
still accelerating (Micron guided to $61.5B next quarter, against $11.3B of revenue a year ago). The risks
are the ones that hit long-duration, crowded winners. The 10-year yield is at a 2007 high (5.26%), the Fed is
hiking, the earnings yield (5.2%) offers almost no premium over Treasuries, and CAPE is 41. The same five AI
names the agent now holds fell 26-57% in July. The live book carries about 75% of its measured risk in that
one theme, has moved 0.92 with MTUM over the past 60 days, and has a beta of about 1.2-1.4. Its non-AI half
recently moved opposite the AI half, which softened a replay of July (-5.7%), but that offset partly reflects
how the names were chosen and should not be relied on. In effect, the book is a leveraged position on the
AI momentum trend continuing.

**Bottom line.** Keep the paper experiment, because it is cheap, well-instrumented and informative, but change what
it is measured against. First make the backtest point-in-time (P0), then judge the agent against SPMO/MTUM over
years, not against SPY over twelve months. On the honest evidence, the burden of proof is on the 18-name design
to beat a 0.13% ETF running the same idea, and so far it hasn't. *(Research on a simulated strategy, not investment advice.)*

---

## Appendix: reproduce everything

```
.venv/bin/python research/fetch_data.py        # OHLCV + benchmark ETFs (~40 s)
.venv/bin/python research/pit_universe.py      # point-in-time S&P 500/400 membership (~80 s)
.venv/bin/python research/data_quality.py      # Phase 2 audit
.venv/bin/python research/factor_tests.py      # H1, H4 and conditional tests
.venv/bin/python research/engine.py            # proves the research engine == backtest.py
.venv/bin/python research/strategy_tests.py    # H2, H3, significance (~50 s)
.venv/bin/python research/robustness.py        # rebalance-timing luck, attribution (~2.5 min)
.venv/bin/python research/decompose_spmo.py    # H5
.venv/bin/python research/risk_controls.py     # correlation caps vs inverse-vol sizing (section 9, item 7)
.venv/bin/python research/current_portfolio.py # section 7
```
Outputs are in `research/results/` (markdown tables, pickles, and `equity_curves.html`, an interactive chart).
None of the agent's own files (`strategy.py`, `mandate.yaml`, `broker_state/`, ...) were modified.
