# Account B journal (insider buying + innovation + founder-led, Risk x2)

Every change to account B's rules, data or execution, newest last. Rules live in STRATEGY.md.

## 2026-10-02: set up (not trading yet)
- The user asked to build a strategy from published research on founder-led companies, insider buying and
  patents/innovation, without backtests, and run it on a new higher-risk Alpaca paper account. Choices (in chat): a
  new paper account, SEC Form 4 data using the user's email for sec.gov requests, R&D now plus patents once a
  PatentsView key exists, Risk x2 risk rules.
- Research checked by a subagent: insiders strongest, innovation moderate (mostly small caps), founders weakest
  (one 1993-2002 study). Published effects average 58% lower after publication. Rules fixed in STRATEGY.md before any
  trade.
- Built: insider_founder/sec_form4.py (Form 4 fetch and parse), rnd.py (R&D and revenue frames), signals.py (ranked
  signal), trade_alpaca_b.py (second-account wrapper: own keys, state, reports and kill switch; account A untouched).
- Waiting on: the user creating the second paper account and storing its keys in the Keychain; the first --check
  and --dry-run; the user's go-ahead for a daily scheduled task.

## 2026-10-02: founder list and one pre-trade clarification
- Founder list (data/founders.csv): 64 verified founder-CEO companies (37 S&P 500, 27 S&P 400), each with a 2025-26
  source, plus 16 recorded exclusions (e.g. Berkshire: Greg Abel CEO since 2026-01-01; Oracle, Netflix, Prologis).
  Borderline but kept: TKO, PSKY, PR (founders of a predecessor or merged company). Coming changes to check at the next
  refresh: STLD (CEO change 2027-01-01), PSKY (becomes Skydance, ticker SKYD), PEN and ROKU (being acquired).
- Clarification before any trade: companies under a signed acquisition agreement are excluded from the signal
  (data/pending_acquisitions.csv: PEN, ROKU).

## 2026-10-02: key mix-up caught on the first check (no orders placed)
- The first `--check` with the keys stored as account B connected to the v1.6 account (number ending E6B0, 18
  positions), and v1.6's own stored keys started failing (401). The new keys had been generated while the v1.6
  account was selected, which also invalidated v1.6's old keys. No order was placed by either account.
- Done: created KILL_SWITCH_B; set the wrongly recorded account number aside
  (broker_state_b/account.txt.wrong-keys-2026-10-02). Added two guards to trade_alpaca_b.py: refuse if the account
  number ends like v1.6's (from its latest report), and refuse to adopt a first-time account that already holds
  positions. Verified both refuse the mis-stored keys.
- Needed from the user: store v1.6's current keys as alpaca-paper-key/secret, and generate the new account's keys
  (with the new account selected) as alpaca-paper-b-key/secret. Then re-check both accounts; remove KILL_SWITCH_B
  only after account B checks out empty and different from v1.6.

## 2026-10-02: keys fixed, both accounts verified (read-only)
- v1.6 (account A): account ending E6B0 connects again (equity $99,899, 18 positions, no open orders).
- Account B: account ending 1O86, $100,000 cash, no positions; its number is recorded in broker_state_b/account.txt.
- KILL_SWITCH_B stays in place until the user approves real trading; it now blocks only real orders, so --check and
  --dry-run can run while it's there.

## 2026-10-02: first signal and dry run (no orders)
- Form 4 fetch: 26,709 filings for all 903 universe companies (last 190 days). Signal: 281 candidates; 176 with
  qualifying insider purchases (44 clusters), 81 innovation, 62 founders. Spot checks passed (Insulet: CEO and two
  directors bought; Boston Scientific: five directors; GameStop: CEO Ryan Cohen bought 700,000 shares on 2026-10-02;
  R&D/value matches filings).
- Dry run on account B: 8 buys of about $10,556 each (84% invested; cap 95% in risk-on): PODD, HUBS, PFE, HOG, ELAN,
  BSX, APTV, plus CELH (TSCO in the first dry run, when 16 Yahoo downloads failed). The engine's quality screen
  rejected several higher-ranked names (now written into STRATEGY.md).
- Fixed the report wording for account B (it reused v1.6's momentum thesis text); each pick now states its insider,
  R&D and founder signals, and every report carries an account B header.
- Waiting on the user: removing KILL_SWITCH_B and approving a weekday scheduled task.

## 2026-10-02: approved to trade from Monday 2026-10-05
- The user chose "Yes, start Monday": KILL_SWITCH_B removed; scheduled task `account-b-paper-trading-run` created,
  weekdays at 12:32 PM PT (after account A's 12:04 run): Form 4 update (14 days), signal rebuild (monthly R&D and
  share refresh on the first weekday), trade_alpaca_b.py, report. Quarterly reminder to review the founder and
  pending-acquisition lists (asks the user; never edits them itself).
- signals.py build gained --refresh (re-downloads SEC share counts).

## 2026-12-28: the daily run no longer needs Claude
- Until now Claude started the run. 22 of the 40 runs since 2026-10-26 never got to their first step, 20 of them because
  Claude was not available. On those days nothing checked the stop-losses, and the rebalances of November and December
  came late.
- Now macOS starts insider_founder/daily.py at the same time, weekdays at 12:32 PM. The commands and their order are the
  same, with three differences:
  - The Form 4 update covers the signal's whole 180 days instead of the last 14. Filings are only downloaded once, so
    this costs nothing, and a longer break leaves no hole. There was one: no filings from 2026-12-03 and 2026-12-04.
  - The monthly download of R&D data and share counts happens in the first run of a month, not only on its first
    weekday.
  - If the trader doesn't finish, or an order doesn't go through, the run starts again every two hours until 8:32 PM. If
    only another step fails, the trader goes on with the last signal, and the next day's run gets what is missing.
- Claude only reads the log and the trader's report afterwards, and explains them.
- The user asked for this in chat. Tests: tests/test_daily.py.

## 2026-12-28: a stock without a price no longer drops out unnoticed
- Until now, a stock that Yahoo gave no price for lost its innovation score, and the signal was built anyway. On
  2026-12-25 Yahoo lost 528 of 903 prices, and 449 when the build was run again. That day's signal had 44 innovation
  scores instead of 90.
- Now the signal and the trader ask for the missing prices again after 90 seconds, one stock at a time. If they still miss
  one that they need, they download the S&P 500 + 400 list again, because a stock that was taken over or renamed never
  gets a price again: 10 of the 11 stocks that left the list since 2026-10-01 have none.
- The signal needs 338 prices, those of the companies that spend on R&D and whose number of shares is known. If a stock on
  the new list still has none, the build stops with an error, and the last signal stays.
- The monthly trades need a price for SPY and for every stock with a score. If one is missing, they wait. Until now, a lost
  price for the last day would have made the trader sell a stock that it holds.
- The stop-losses don't wait. A held stock without a price from Yahoo counts with the broker's price, where the trader
  used to stop with an error. And a signal that is more than 4 days old now holds back only the monthly trades, not the
  whole run. Otherwise a price that stays missing would switch off the stop-losses after a few days.
- A lost price is not a bad sign: a stock without one keeps its last rank when a big loss forces the trader to sell some of
  the weakest. And without a price for SPY, a trading halt goes on.
- If the monthly trades wait, a notification says so, and the run starts again two hours later.
- Two fixes in data.py: an empty answer from Yahoo no longer replaces the saved prices, which stopped the runs from
  2026-10-19 to 2026-10-22. And a footnote in Wikipedia's table is no longer part of a ticker, as in TXCP[35].
- The user decided in chat to ask twice, then download the list again, and only stop if a stock on it has no price.
  Tests: tests/test_signals.py and tests/test_missing_prices.py.

## 2026-12-28: stocks with equal scores are bought in the order of the rules
- STRATEGY.md says that ties go to the more recent insider filing, then to the higher R&D by market value. The signal was
  sorted that way, but the trader sorted it again by score alone, and that mixed up equal scores.
- It matters, because many stocks have the same score. On 2026-12-28, 19 of them had a 6, and 16 of those fit into the top
  20. With that day's signal and prices, the trader took DKS, GME and SPG, where the rule gives ACN, AMH and WCC. Which
  ones it took also changed whenever another stock dropped out, even one far down the list.
- Now the trader keeps the signal's order. The rule itself hasn't changed.
- The user asked for this in chat. Tests: tests/test_signals.py and tests/test_missing_prices.py.

## 2026-12-29: a later start makes up for trades that waited or were refused
- A code review found that starting again only helped once. When the monthly trades had to wait, the trader still counted
  the day as done. If a price had been missing at 12:32 and 2:32 PM on 2027-01-05, the three starts after that and the run
  on the next day would only have said "Already ran", and the monthly trades would have been tried again on 2027-01-07.
- An order that the broker refused in the monthly trades was not sent again until the next month.
- Now every later start tries again until nothing has to wait and every order has gone through. The trader reuses the prices
  that it has saved for the day, but it downloads them again if one is missing for the last day.
- After a refused order, each try does the whole review again with the newest signal and prices, so it can also trade other
  stocks than the refused one. What went through stays. A refused purchase doesn't count as one of the month's 5 new stocks,
  and a stock that needs the money of a refused sale waits for it. Otherwise it would be bought too small, and stay so.
- One missing day in the middle was enough to leave a stock without a 200-day average for 200 days. The trader only keeps
  stocks whose numbers are complete, so it would have sold that stock, or never bought it. Yahoo lacks some days for good,
  such as 2026-11-30 for CBSH, so waiting doesn't help. Now a stock counts as unchanged on such a day, in price and volume,
  and the report names it. There is no limit, because one gap in 2026 was 22 days in a row (PSKY).
- A stock that Yahoo gave no company data for was passed over, so on a bad day the trader could have bought other stocks, or
  none, for a whole month. Now it asks twice, and if there is still no data, the monthly trades wait. On 2026-12-29 Yahoo
  had data for all 102 companies that were tried.
- The modes with several tranches work the same way now. There, a missing price for SPY made the trader sell. Only account A
  has such a mode, and its daily run is switched off.
- If the trader tries more than once for a trading day, the report has every try.
- When nothing goes wrong, the trades are the same as before. That was tried with real prices and a pretend account.
- The user asked for the fix in chat. Tests: tests/test_missing_prices.py.

## 2026-12-29: a later try no longer buys back what was just sold
- A code review found that when the monthly trades had to wait, or an order was refused, the next try could buy a stock that
  a stop had sold hours before. Only a loss that the trader had recorded kept a stock out (31 days, wash-sale rule). A
  trailing stop that sells at a gain is no loss, and a sale wasn't recorded if Alpaca's answer to the order got lost.
- Now the trader remembers what it has sold since the monthly trades became due, and they don't buy it back. The next stock
  on the list takes its place. Once they are done, that is forgotten, so the next month's trades may buy the stock again.
- A stock that the trader held, and that the account no longer has, counts as sold. So it doesn't matter any more if an
  answer gets lost, or if the trader is stopped before it saves its records. If the stock was below its cost, it isn't
  bought again for 31 days.
- A stock that was sold at a gain before the monthly trades became due may still be bought by them. That rule is the same as
  before.
- The modes with several tranches still have the gap. Only account A has such a mode, and its daily run is switched off.
- When nothing goes wrong, the trades are the same as before. That was tried with real prices and a pretend account.
- The user asked for the fix in chat. Tests: tests/test_missing_prices.py.
