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
