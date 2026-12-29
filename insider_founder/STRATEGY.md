# Account B: insider buying + innovation + founder-led (forward test)

Written 2026-10-02, before any trade, at the user's request: a strategy built from published research **without a
backtest** (free data can't backtest it), run on a **second Alpaca paper account** with **Risk x2** rules. The first
account (v1.6, momentum) is unaffected. Rules below are fixed in advance; any change is logged in `JOURNAL.md` with a
date and reason, and only on the user's request.

## Evidence the rules come from (verified 2026-10-02)

| Signal | Research | What it found | Strength |
|---|---|---|---|
| Insider buying | Cohen, Malloy & Pomorski (2012, *Journal of Finance*) | "Opportunistic" insider purchases: 4-factor alpha 0.72%/month value-weighted, 1.58% equal-weighted (1989-2007); holds in large and small stocks; gains build over ~6 months | Strongest |
| | Lakonishok & Lee (2001, *RFS*); Jeng, Metrick & Zeckhauser (2003, *REStat*) | Purchases predict returns, sales don't; effect weaker in the largest stocks; the tiniest purchases earn less | |
| | Alldredge & Blank (2019, *J. Financial Research*); Kang, Kim & Wang (2018 WP) | Clusters (several insiders buying within days) beat solo purchases (e.g. 6.4% vs 4.0% over 90 days) | |
| | Jagolinzer (2009, *Management Science*); SEC Form 4 checkbox since Apr 2023 | Pre-planned (Rule 10b5-1) trades carry little information | |
| Innovation | Chan, Lakonishok & Sougiannis (2001, *JF*) | Top fifth by R&D ÷ market value: +6.1%/yr adjusted (1975-95); replicated at 1.23%/month; much weaker in large caps (1.8%/yr) | Moderate |
| | Eberhart, Maxwell & Siddique (2004, *JF*) | Large R&D increases (R&D/assets and R&D/sales ≥ 5%, R&D up ≥ 5%, R&D/assets up ≥ 5%) → positive long-run returns; replicated at 0.29%/month | |
| | Hirshleifer, Hsu & Li (2013, *JFE*) | Patents per R&D capital: top third +0.27%/month VW alpha; weak in large caps | |
| Founder-led | Fahlenbrach (2009, *JFQA*) | Founder-CEO firms: +0.89%/month VW 4-factor alpha, about +4.4%/yr after controls (1993-2002); no later test | Weakest |
| Decay | McLean & Pontiff (2016, *JF*); Chen & Velikov (2023, *JFQA*) | Published predictors earn 58% less after publication; after costs the average anomaly nets ~0.04%/month | Expect little |

## Rules

**Universe.** `data/universe.csv` (S&P 500 + S&P MidCap 400, about 900 stocks). The main engine's eligibility
filters apply (price, liquidity, history, no extreme one-month jump). The 200-day-average filter does **not** apply,
because insiders often buy after declines. The first run of each month downloads the list again, and so does a run that
doesn't get a price it needs (see Missing prices).

**1. Insider score (weight 3).** Qualifying trade: a Form 4 open-market purchase (transaction code P, shares acquired)
by an officer or director, not marked as a Rule 10b5-1 plan trade, worth at least $25,000, filed in the last 180 days.
Per company: 2 if at least two different insiders made qualifying purchases within 3 calendar days of each other (a
cluster), otherwise 1; halved if the latest qualifying filing is more than 90 days old. The "routine insider" filter of
Cohen, Malloy & Pomorski needs 3 years of an insider's history and is not applied until that history exists.

**2. Innovation score (weight 1.5).** 1 if the company is in the top fifth of the universe by R&D expense (latest
fiscal year in SEC filings, usable 90 days after the period end) divided by market value (SEC cover-page shares x
latest close), among companies reporting R&D. Plus 0.5 for a large R&D increase (Eberhart thresholds above). Plus 0.5
for the top third by patents granted per R&D capital once a PatentsView API key is available (not yet).

**3. Founder score (weight 1).** 1 if the current CEO founded or co-founded the company, from a sourced list
(`data/founders.csv`), refreshed every quarter and whenever a CEO change is announced.

**Exclusion.** Companies under a signed agreement to be acquired (`data/pending_acquisitions.csv`) are left out:
their price tracks the deal, not the business. Added 2026-10-02, before any trade.

**Composite.** score = 3 x insider + 1.5 x innovation + 1 x founder. Candidates are stocks with score > 0, ranked by
score. Ties go to the more recent insider filing, then the higher R&D ÷ market value.

**Portfolio and risk (Risk x2, unchanged from `risk_modes.yaml` mode `riskx2`).** 8-10 stocks, up to 16% each,
sectors up to 50%, rebalanced on the first trading day of each month. Buy from the top 20 ranks and hold while ranked
in the top 38; a stock whose signal expires drops off the list and is sold at the next rebalance. Stop-loss -40%,
trailing stop -50%, drawdown ladder at -30% / -44% / -60%, 80% invested when SPY is below its 200-day average.

**Inherited engine rule (clarified 2026-10-02, before any trade).** The main engine's quality screen applies to every buy:
positive operating margin, positive free cash flow, debt/equity at most 3x, market cap above the mandate minimum (Yahoo
fundamentals). It rejected, for example, GameStop and real-estate trusts in the first dry run, and it is consistent with
the lab's avoid-list findings (round 28).

**Daily run** (weekdays at 12:32 PM Pacific, half an hour before the market closes): `insider_founder/daily.py` updates
the Form 4 filings, rebuilds the signal, then runs `trade_alpaca_b.py`. The first run of a month also downloads the R&D
data and the share counts again.

macOS starts the run by itself (`daily.py on` and `daily.py off`). It starts again every two hours until 8:32 PM, but
only until the trader has finished. If a step fails or the monthly trades have to wait, a notification says so. If they had
to wait or an order didn't go through, every later start tries again, also on the next days. The logs are in
`insider_founder/logs/`.

**Refused orders** (added 2026-12-29). The monthly trades are only done when every order has gone through. Until then, each
try does the whole review again with the newest signal and prices. What went through stays. A refused purchase doesn't count
as one of the month's 5 new stocks, and a stock that needs the money of a refused sale waits for it. A stock that was sold
since the monthly trades became due isn't bought back by them. The next one on the list takes its place. A held stock that the
account no longer has counts as sold, too, because the answer to an order can get lost.

**Missing prices** (added 2026-12-28). Yahoo loses some prices at random, so the signal and the trader ask for missing ones
again after 90 seconds. A stock that was taken over or renamed never gets one, so if a needed price is still missing, the
stock list is downloaded again. If the stock is still on it:
- The signal stays as it is. It needs a price for every company that spends on R&D and whose number of shares is known.
- The monthly trades wait. They need a price for SPY and for every stock with a score, and a signal that is at most 4 days
  old.
- The stop-losses are still checked. A held stock without a price from Yahoo counts with the broker's price. Without a
  price for SPY, the market counts as below its 200-day average for that day.

**Missing days and company data** (added 2026-12-29). Yahoo also lacks some days in the past for good, such as 2026-11-30 for
CBSH, so the monthly trades don't wait for those. On such a day a stock counts as unchanged, in price and volume, and the
report names it. Otherwise a single missing day would leave a stock without a 200-day average for 200 days, and the trader
would sell it, or never buy it. Before the trader buys a stock, it checks the company's data from Yahoo (margin, cash flow
and debt). If there is none, and none when it asks again after 90 seconds, the monthly trades wait.

## How it will be judged

A forward test on the paper account from its first trade. Benchmarks: SPY and SPMO. Checkpoints: one year (report
only; too short to judge) and three years (Sharpe and worst drawdown against both benchmarks). Realistic expectation,
given the decay research: roughly market-like returns with higher volatility. An edge, if one exists, is likely small.

## Data and safety

- Form 4 filings: www.sec.gov with the user's contact email in the User-Agent (authorized by the user on 2026-10-02,
  for sec.gov only; set in `config.yaml`). Under 10 requests a second.
- R&D, revenue, assets, shares: data.sec.gov XBRL frames. Prices: the main pipeline's Yahoo data.
- Account B keys: Keychain services `alpaca-paper-b-key` / `alpaca-paper-b-secret`, which the user stores. The code
  refuses account A's keys, non-paper keys, and a switch to a different account than the one first recorded.
- Kill switches: `KILL_SWITCH` stops both accounts, `KILL_SWITCH_B` stops this one.
