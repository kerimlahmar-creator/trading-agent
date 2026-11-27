# ROUND 2: Live operator (operator)

**Read:** ROUND1-TALLY.md, every ADDENDUM-01* (01A items 1-13, 01B items 14-25), all six Round 1 reports, and VERIFICATION.md (V60-V68 and V96 in detail). No other ROUND2-*.md was read.

**Vote:** D
**Changed from round 1:** no. D is my Round 1 position written as an option: ask about ETFs first; on yes, #1 moves to first; on no, run #2. I add two conditions to the "no" branch: #2 is judged first in its research form against the round-5 replica (researcher §5), and the branch is capped at 2 trials (ADDENDUM-01B item 19; researcher's estimate of under 5% for the mandate form).
**Confidence:** medium

## 1. Vote and reason

**D: ask the mandate / ETF question first, then run one branch, capped at 2 trials, under the corrected bar, and stop afterwards.**

1. **A strategy the account cannot run is worth zero to the account.** The verifier confirmed every code fact behind this (V60-V64, V96).
   - #1 and #4 break the ETF exclusion under every mode, and no mode can override it (ADDENDUM-01A item 3).
   - They also break the position minimum, the weight cap and `cash.max_normal` (item 4).
   - Any buy above the order cap aborts the whole run, and the engine has no order-splitting code (item 20).

   Whether #1 is research or a curiosity depends on a decision only the user can make, and asking takes minutes. The tally lists this coupling as D's main risk. For my seat it is the point: the research choice should follow what can be deployed, because an untradeable pass still adds a trial and still raises the false-win risk the statistician quantified (7-14% of no-edge candidates pass).
2. **Neither A nor B can be deployed by itself either, so neither is a clean first move without the question.**
   - **A:** #1 can be deployed only after a mandate change.
   - **B:** the form of #2 with some odds is the 100-name research form (researcher: 10-15%). That form is **also** untradeable (V96). It breaks the 20-position maximum and the minimum weight. Its first build is about 100 buys, and every rebalance re-weights every holding (`research/round5.py`: "re-set at every rebalance"), so up to about 100 orders against a cap of 25 per run. That count is an *estimate* from the design, not measured.
   - The tradeable form of #2 (8-10 per tranche, or 15-20 names) is the agent engine with a new signal. The researcher puts its odds under 5%, and a close relative already lost (variant 14: 0.33 vs 0.42, inside the noise band; item 14).

   So B also leads to a mandate question (100 names, order cap) if it passes in research form. Better to put both questions to the user at once.
3. **What D asks the user (my wording):**
   - Q1: "May the account hold ETFs (SPMO, and a T-bill ETF or idle cash) as one position up to 100%? Never / only if a backtest keeps drawdown within 30% / yes."
   - Q2: "May a stock picker hold about 100 names at about 1% each, with orders split over several days?"

   How the answers set the branch:
   - **Q1 "never":** A is dead.
   - **Q1 "only if within 30%":** run A as the risk seat frames it, as a drawdown control. This answers the risk seat's fair objection that the user might decide differently with #1's result in hand.
   - **Q1 "yes":** plain SPMO is operationally simpler than #1, so #1 has to beat holding SPMO, not just match it.
   - **Q2 "no" (and Q1 "never"):** B's research form is only a diagnostic, and its second trial (the mandate form) is the only one that could go live.
4. **The stop rule protects my seat as well.** At most 2 trials in the branch, the corrected bar fixed before any run, and the beat-SPMO line ends after the branch (Q5). Fewer live changes in sight means fewer order bursts, fewer migrations and fewer new code paths.
5. **Nothing above changes live trading before the v1.6 migration finishes** on trading day 16, 2026-10-22 (V68). No candidate result can be deployed before then anyway.

**Answers to the tally's section G:**
- **Q1 (#1 or #2 first):** neither, before the user answers. My Round 1 reason for #2 ("tradeable unchanged") holds only for the low-odds mandate form (item 19, V96). So I no longer argue #2 is the better first build. I argue only that it is the family to run if ETFs are refused.
- **Q2 (the bar):** I would sign the following.
  - The statistician's one-sided paired test, with the family of designs tested against SPMO counted.
  - Worst drawdown within 30% on **every** schedule (risk).
  - One fixed Sharpe frequency and start date, with SPMO re-measured through the same code (data).
  - For #1, a comparison against SPMO de-levered to the same volatility (risk).
  - Operational pass conditions, checked in the backtest:
    - at most 25 orders per run under the caps of the mode it would run in (or an order-splitting rule fixed in advance);
    - every buy within the cap;
    - turnover reported;
    - run with the drawdown ladder it would live under, or with a written waiver from the user.
- **Q3 (mandate question before research, or only before deployment):** before research, for #1 and #4. The question is free, and the answer decides whether their trial is worth spending. Only the user can answer it, and research cannot answer it for them. For stock pickers it matters only for the 100-name form (Q2 to the user above).
- **Q4 (#2's residual model):**
  - Market plus sector, with sector returns built from constituents. It needs no external feed and fails safe live.
  - Market-only is also acceptable.
  - FF3 only with an explicit 1-2 month lag in both the backtest and live.
  - Refetch prices back to 2012-10; do not shorten the window.
  - Fix the cache start-date check (V64) before any live use.
- **Q5 (trial budget):** at most 2 trials in the chosen branch; stop at the first failure; the beat-SPMO line ends after the branch.
- **Q6 (if everything fails):** see section 5. Keep v1.6 and put the hold-SPMO decision to the user with its operating spec.

## 2. Response to other members

| Member | Point | Agree / disagree | Why |
|---|---|---|---|
| researcher | Judge #2 first in the 100-name round-5 backtester against the replica (0.75), to isolate the signal | **Agree** as a diagnostic | It is the cleanest single trial, and it removes the rebuild penalty from the comparison. |
| researcher | That form is what should be judged before a mandate-form trial | **Disagree** that a pass there means anything to the account | The 100-name form breaks max positions, min weight and the 25-orders-per-run cap (V96; first build about 100 buys). A research-form pass deploys nothing. Only the second, mandate-form trial can go live, and that one also has to be compared with live v1.6 (0.51), the thing it would replace. Same trial, one extra comparison, no extra trial. |
| statistician | The bar cannot see 0.05; use a paired test, count the family, and check #1 on pre-2015 data first | **Agree** | The pre-2015 check spends no in-window trial. I adopt it as the gate for branch A. |
| statistician | "Run only #1; if it fails, stop" | **Disagree** on ordering | If the user says ETFs never, that single trial is spent on something the account can never hold, and it adds to the family the statistician wants to keep small. The ETF question costs nothing and should come first. |
| skeptic | Ask the user first; at most 2 candidates; end the line afterwards | **Agree** | This is the same first step and budget as D. |
| skeptic | #2 "already tested twice and lost", so rank it last | **Disagree** in part | Item 14 shows the earlier tests were a market-only residual on a 231-day beta inside the ~18-name engine, and a signal test on today's survivorship-biased universe. Both sit inside the noise band. That is weak evidence against a pre-registered 36-month sector or FF3 residual, not a refutation. It does justify the cap of 1-2 trials. |
| skeptic | The unbacktested live quality screen penalises stock pickers | **Agree, and it applies to live now** | V63: the Yahoo-snapshot screen runs live and was never backtested, so live v1.6 is already not the backtested strategy. Separately from this decision, the user should be asked to either backtest it point-in-time (not possible with free data, per the data seat) or switch it off live. |
| risk | The research backtester has no ladder, and the live job applies one | **Agree** | Any candidate must be judged under the risk regime it will run under, or with an explicit waiver from the user. SPMO spent 15 trading days below −22% in 2020 (risk §3), so "SPMO under the mandate" is not SPMO. |
| risk | Build #1 first, judged on drawdown | **Agree** on the framing; **disagree** on doing it before the question | #1 needs four or five mandate changes plus a new target-weight code path for ETFs, order splitting and a decision on the ladder. If the user answers "never", that work is wasted. |
| data | #1 first because its data is clean; FF3 residuals for #2 | **Agree** on #1's data. **Disagree** on FF3 for live | The data seat's own point is that the French factors lag by 1-2 months. Live, that is a silently stale input on rebalance days, which is my red line. A residual on SPY plus sector returns built from constituents uses only prices the job already loads that day. It is less point-in-time in backtest (labels are today's), but it is fail-safe live. |
| data | Rank #4 second | **Disagree** | Operationally #4 holds two 50% positions and switches monthly. Every switch is a buy of about 50%, which trips the order cap, and it needs ETF permission. It is blocked twice, and its list was chosen with hindsight (data's own point). |

## 3. Corrections accepted or disputed

**Accepted:**
- **Items 3, 4, 19, 20 (V60-V64, V96):** confirmed as I reported them.
  - Item 19 cuts against my Round 1 framing: "#2 fits the mandate unchanged" is true only in the 8-10-per-tranche or 15-20-name form, which is the low-odds form.
  - I accept that my Round 1 argument for #2 ("tradeable unchanged") holds only for that form.
- **Item 5 (prices start 2013-06-03):** accepted.
  - Operationally this compounds V64: the live cache `data/prices_recent.pkl` starts 2025-03-31 (V64), so a 36-month signal would also starve live.
  - Fix both the backtest window (refetch back to 2012-10, as the statistician and data seats ask) and the cache start-date check before any #2 trial.
- **Item 7 (SPMO's prices in 2015-17 are stale):** accepted. For live #1 this does not matter, since today's SPMO prices are live. For #1's backtest fills in 2015-17 it matters, as the data seat says.
- **Item 8 (daily vs monthly Sharpe) and items 10/17/18:** accepted. They belong in the bar.
- **Item 12:** the live mode's deflated Sharpe is 86%, not 85%. Accepted (my Round 1 had flagged the label).
- **Item 15:** momentum is the exception in Cederburg et al. Accepted. It modestly helps #1's mechanism, but does not change tradability.
- **Item 16:** SPMO's high-vol months were its best. Accepted. It is consistent with my Round 1 finding that #1 was about 28-33% invested through the 2020 rebound.

**Clarified, not disputed:**
- **V65:** the first 15 fills came at the **open** (the first run was after the close), not at 12:04 PT. So the +1.08% vs the close includes the intraday move and is not a measure of the scheduled-run cost. The live/backtest cost gap remains unmeasured. That keeps my condition of measuring it over the first live months.

**Nothing disputed.**

## 4. What would reverse this vote

- **To A:** the user answers Q1 "yes" or "only if within 30%" before Round 2 closes. D then *is* A. If the statistician's pre-2015 check then fails, A collapses to "hold SPMO plainly", which is the operator's simplest outcome.
- **To C:** any of the following.
  - The user declines to answer, or answers "never" to Q1 and "no" to Q2. B's only deployable trial (the mandate form) then has odds under 5% by the researcher's estimate. I would then prefer C over spending trials.
  - Refetching prices back to 2012-10 for the removed names fails (coverage below the 78% already on disk at the window start), so #2 cannot start honestly at 2015-10-12 without a new start date. A pre-registered later start is acceptable to me only if SPMO is re-measured on the same start (data seat).
- **To B outright:** evidence that the ETF question cannot be put to the user before research begins, *and* a council majority for running something. I would rather run the tradeable family than the untradeable one.

## 5. Dissent to record

D was backed by no seat in Round 1 as stated, so this seat may be in the minority. In its strongest form:

**The council is ranking candidates by the chance of a backtest pass, but the account gains nothing from a pass it cannot trade.** Every option except D spends its first trial before anyone knows whether the winner could ever be held:
- **A** spends it on a single ETF that four or five mandate rules forbid. Its deployment also needs code that does not exist: a target-weight ETF path, order splitting (whose absence aborts the run), and a decision on the ladder.
- **B's first trial** is a 100-name design that breaks the position limits and the 25-orders-per-run cap.

Each such trial still raises the trial count and the chance of a false win, and still produces a "win" the user may then feel pushed to amend the mandate for, which reverses the right order of decisions. The user's answer costs ten minutes and decides which family is worth even one trial. Research is cheap. Deployment changes and false wins are not. If the council chooses A or B without asking, it should at least record that **no result is deployable** until the user rules on:
- ETFs;
- the position count and minimum weight;
- the order cap or order splitting;
- whether the drawdown ladder applies.

It should also record that nothing changes live before 2026-10-22 and before a few months of live-vs-backtest fills exist.

**On Q6, if every candidate fails:**
- Keep v1.6 running. It is inside the mandate in backtest, its worst drawdowns are −28.1% to −29.1%, and its migration finishes on 2026-10-22.
- Put the hold-SPMO decision to the user with its operating spec spelled out:
  - mandate changes for ETFs, position count, weight and cash;
  - order splitting, or about 5 staged buys under the 20% cap;
  - whether the ladder applies, since SPMO's 2020 path would have triggered the 75% cap and, for one day, the halt;
  - the T-bill / idle-cash choice;
  - a one-line revert.
- Holding SPMO is the simplest thing this seat could ever run: one ticker and close to zero orders. If the user wants SPMO's result, that is the honest way to get it, and no candidate is needed.
- Separately, ask the user whether to switch off the live quality screen, which has never been backtested (V63), so that live matches what was tested.
