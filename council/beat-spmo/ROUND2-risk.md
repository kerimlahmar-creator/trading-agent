# ROUND 2: Risk manager (mandate) (risk)

**Read:** ROUND1-TALLY.md, every ADDENDUM-01* (01A, 01B), all Round 1 reports (researcher, statistician, skeptic, data, operator, risk), and the parts of VERIFICATION.md that bear on this seat (V29, V45-V47, V85-V92).

**Vote:** D
**Changed from round 1:** yes. In Round 1 I voted for building #1 first and asking the mandate question only before deployment. Three things moved me:
- **ADDENDUM-01B item 16** (SPMO's high-vol months were its best, also from 2018), together with the operator's measured exposure path (#1 held about 28-33% from late March to mid-June 2020). Together they put a real price on #1's insurance.
- **The skeptic's Round 1 §5:** the mandate answer is free and decides what the research question even is.
- **My own check in section 1:** SPMO scaled statically to 90% already meets the 30% limit at the same Sharpe. That makes the user's answer on ETFs and drawdown tolerance the input that fixes the bar, so it has to come before any run.

**Confidence:** medium

## 1. Vote and reason

My vote is D (ask the user first, then run one branch), subject to the three conditions at the end of this section.

1. **New fact: a mandate-compliant SPMO costs no Sharpe.** I computed SPMO held at a fixed fraction, rebalanced daily, with the rest earning ^IRX, from 2015-10-12 to 2026-09-29 in `research/data/etfs.pkl`. Nothing else is involved, so this is not a backtest of any candidate.

   | Exposure | CAGR | Sharpe | Worst drawdown |
   |---|---|---|---|
   | 100% | 19.1% | 0.85 | −30.9% |
   | 95% | 18.3% | 0.85 | −29.5% |
   | 90% | 17.5% | 0.85 | −28.1% |
   | 85% | 16.7% | 0.85 | −26.7% |
   | 80% | 15.9% | 0.85 | −25.2% |

   - At 90%, the T-bill share is 10%, inside `cash.max_normal: 0.15`.
   - So "SPMO inside the 30% limit" is a one-line static allocation. In this window it has the same Sharpe as SPMO and the same drawdown headroom as live v1.6 (−28.1% to −29.6%). It also earns 17.5% a year against v1.6's 10.0%.

2. **This corrects my own Round 1 framing.** I said I would accept "Sharpe within about 0.05 of SPMO at about −25% drawdown". The table shows that bar is too lax: SPMO at 80% reaches −25.2% with the full 0.85 Sharpe.
   - Any drawdown "win" must beat static de-levering at the same drawdown. A dynamic rule has to earn its complexity against this line, not against SPMO at 100%.
   - For #1 this is the real question: does timing exposure by volatility beat holding a fixed share of SPMO, at the same worst drawdown?
   - Item 16 and the 2020 rebound path make me expect the answer is no in-window (estimate). The only place #1 could still win is a slow 2008-type bear, which the window does not contain.

3. **That is why the mandate question now comes first.** The drawdown leg of the bar is a mandate parameter, and the user sets it.
   - If the user allows ETFs, the user should also say whether the 30% limit applies to an SPMO holding. The risk-seat default would then be static SPMO at about 85-90% plus T-bills. #1 runs once, only to see whether it beats that static line at matched drawdown and in a pre-2015 stress test.
   - If the user does not allow ETFs, #1 and the static line are both moot, and the question becomes whether a stock picker can stay inside 30%.
   - Running #1 before the answer would pre-register a bar whose key parameter may change.

4. **What my seat gains and loses.** D costs zero trials before the answer. It puts the account owner's tolerance, which is my constituency, in front of the owner, rather than inferring it from a 2026-09-30 benchmark choice (ADDENDUM-01A item 13). I lose the comfort of a drawdown-control experiment run "just in case". I accept that, because the static line answers most of what that experiment would.

**Conditions on my vote for D:**
- (a) The question to the user covers drawdown tolerance as well as ETFs (section 5).
- (b) The yes-branch (A) is judged against static de-levered SPMO at matched drawdown, not SPMO at 100%.
- (c) The no-branch (B) is judged in its tradeable form, with worst drawdown no deeper than −30% on every schedule. If it fails, keep v1.6 and stop.

## 2. Response to other members

| Member | Point | Agree / disagree | Why |
|---|---|---|---|
| researcher | SPMO's high-vol third is its best; #1 sits about 30% invested through the 2020 rebound | **Agree** | Confirmed (V45, item 16) and consistent with the operator's exposure path. It hits exactly my seat's stated blind spot, the cost of missing rebounds. It is the main reason I no longer back running #1 before the mandate answer. |
| researcher | #2's pass test keeps "worst drawdown no deeper than −30.9%" | **Disagree** | That admits a mandate breach (item 9). The researcher's evidence that residual winners carry different risk (beta 1.08 vs 1.04) did not reproduce: 1.03 vs 1.04 (item 22). So no evidence on file says #2 draws down less than SPMO-style picks. |
| statistician | The drawdown leg is "close to built into #1"; a drawdown pass resting on one event is not evidence | **Agree, and I go further** | The static table above shows any lower exposure passes the in-window drawdown leg. The leg has to be "beat static scaling at matched drawdown", or it tests nothing. |
| statistician | The pre-2015 gate is defined on Sharpe gains (≥ 0.15 in both halves of the momentum decile) | **Partly disagree** | For a capped 1.0x overlay, Sharpe is the wrong first gate. Holding T-bills cannot raise the excess Sharpe, so the overlay can only win by timing. The gate should also report worst drawdown against a static allocation with the same average exposure, on SPY 2002-2015 and the momentum decile, because tail risk is what the overlay is for. |
| skeptic | Ask the mandate question first; zero trials | **Agree** (changed) | Reason in section 1, point 3. |
| skeptic | "Holding SPMO closes the gap by construction" | **Disagree in part** | Holding SPMO at 100% breaches the 30% limit in-window (−30.9%), and outside the window an S&P 500-type bear was −55% (SPY 2002-2026, V85). The mandate-compliant form is about 90% SPMO, which costs about 1.6 points of CAGR a year (fact, table above). It matches SPMO's Sharpe, not its return, and gives no tail protection beyond the 10% in cash. |
| skeptic | Would accept #1 as a drawdown win at "at least 90% of SPMO's Sharpe" | **Disagree** | Static scaling keeps 100% of SPMO's Sharpe, so 90% would accept a rule that is worse than doing the obvious thing. |
| operator | #2 first because it is tradeable unchanged | **Disagree** | Tradeable is not compliant on drawdown. In this engine, only inverse-vol sizing has kept a stock picker inside 30%: v1.6 at −28.1% to −29.6%; Focused T4 without it, with the ladder, at −34.1% to −42.1% (V87). A #2 in mandate form needs the same sizing, and an explicit check, before my seat accepts it. |
| operator | The research backtester has no ladder; a buy over the order cap aborts the whole run | **Agree** | Any candidate that would run with the ladder must also be reported with it on. A static 90% SPMO holding would need order splitting or a new path before it could run (item 20). |
| data | #1 is clean on data; MTUM and SPY as pre-registered controls | **Agree** | I add SPY 2002-2015 as the stress control for the tail question, on disk in `round5_funds.pkl`. |

## 3. Corrections accepted or disputed

- **Items 9 and 23 (drawdown leg looser than the mandate; ladder reset lets drawdown exceed 30%):** accepted. Both were my Round 1 points and are now verified (V87).
- **Item 12 (my card's "168 days below −30%" belongs to an earlier mode):** accepted.
- **Item 23's range "−28.1% to −29.1%" for v1.6:** disputed. VERIFICATION.md V86 confirms −29.12, −28.75, −29.57, −28.31, −28.06%, from `backtest_results/round4.json` `variants/r4_inv_vol/runs`, and I read the same values. The upper figure is −29.6%, and item 23 contradicts its own source. The point matters to this seat: the headroom is 0.4 points on one schedule, not 0.9.
- **Item 15 (Cederburg et al.: momentum is the exception; the market factor is worse in real time, 0.42 vs 0.46):** accepted, and it matters only modestly to me. Those are Sharpe and certainty-equivalent results for leveraged long-short or factor portfolios. With SPMO at correlation 0.85 with SPY, I treat the market-factor result as the closer analogue for a capped long-only overlay (assumption). That lowers #1's chance on the Sharpe leg. It says nothing direct about tail drawdown, which is what my seat wants from #1.
- **Item 16 (SPMO's high-vol months were its best, robust from 2018):** accepted, and it matters a lot to me. In this window, insurance by vol-timing was paid for with the best months. Each tercile Sharpe has a standard error of about 0.5 (V45), so this is a pattern rather than a proof. Together with item 14 (a 20% vol target on the agent's own curve gave −36.7% against −36.1%, so no drawdown gain), the in-sample evidence that vol-timing improves drawdown per unit of return here is now negative.
- **Item 14 (earlier tests were relatives, not the candidates):** accepted. The agent-curve vol target is weak evidence for SPMO, but it is the only in-house drawdown result for a vol target, and it went the wrong way.
- **Items 4 and 20 (four rule breaches for #1; order cap aborts the run):** accepted. They apply equally to a static SPMO holding, so the user's mandate answer gates both.

## 4. What would reverse this vote

- **To A (run #1 now, before the answer):** if the user says the 30% limit stays and ETFs are likely allowed, but the user wants evidence first. I would also switch if a source or check shows static de-levering fails the 30% limit in some pre-2015 bear while vol-timing passes. The cheapest version is SPY 2002-2015: static scaling at the same average exposure versus the pre-registered 18%/63-day rule, worst drawdown in 2007-09. That is the statistician's gate with a drawdown column added.
- **To C (do nothing):** if the user answers "no ETFs" and #2 cannot be specified in mandate form with inverse-vol sizing. Then the only compliant line is v1.6, which already meets the limit, and I would stop.
- **To B outright:** a source showing that long-only residual-momentum portfolios in large caps have materially smaller drawdowns than total-return momentum at the same holding count. I searched the web for this in Round 1 and found nothing, and item 22's beta result points the other way. Not finding it is not proof that none exists.

## 5. Dissent to record

On the first-build question this seat is in the minority (D had no Round 1 backers). The full argument:

- **Sharpe is the wrong yardstick for this account.** Holding T-bills changes no excess Sharpe, so the risk-relevant comparison is at **matched drawdown**.
- **At matched drawdown, the trivial benchmark is static SPMO.** SPMO held at 90% (10% T-bills, inside the cash cap) made 17.5% a year at Sharpe 0.85 with a −28.1% worst drawdown. That equals live v1.6's drawdown headroom with 7.5 points a year more return.
- **No candidate has earned a slot unless it beats that static line at matched drawdown.** Every "beat SPMO at 100%" bar that allows −30.9% passes a mandate breach. Every "near SPMO's Sharpe at lower drawdown" bar, including my own Round 1 version and the skeptic's 90%-of-Sharpe version, passes something static scaling already dominates.
- **The window cannot see the risk that matters most.** SPY's worst drawdown was −33.7% in-window against −55.2% over 2002-2026, and no stock data on disk predates 2013-06. So "inside 30%" in-window is a weak claim for every option, including v1.6 and static SPMO. The user must be told that no long-only, at-least-85%-invested strategy can promise the 30% limit in a 2008 repeat. The ladder's high-water-mark reset means the mandate does not promise it either (V87).

**Answers to section G that bear on this seat:**

- **Q2: the bar I would sign.** It must be written before any run and computed with one daily excess-Sharpe convention, through the same code for candidate and benchmark.
  1. **Drawdown gate:** worst drawdown no deeper than −30% on every schedule, on daily closes. Report it with the ladder off. Report it with the ladder on as well if the strategy would run under it.
  2. **Matched-drawdown test:** the candidate's CAGR must beat SPMO statically scaled to the candidate's own worst in-window drawdown (that is, a Calmar ratio above SPMO's 0.62). Its Sharpe point estimate must be no lower than SPMO's 0.85. The statistician's paired one-sided test is reported, and is required before anyone says "beats SPMO".
  3. **Stress report (veto for overlays):** SPY 2002-2015 under the same rule must show a 2007-09 worst drawdown no deeper than −35%, and shallower than static SPY at the same average exposure. For stock pickers, a written statement that no pre-2013 stress test was possible.
  4. **Sanity checks with veto power:** July 2019 onwards and curves cut at 2025-12-31.

  A candidate that passes 1 and 3 but not 2 is "a mandate-compliant alternative that static SPMO beats", and is not adopted.
- **Q3: before any research.** It is free, and the answer sets the drawdown parameter of the bar.
- **Q5: trial budget and stop rule.** A budget of 2: one branch run, plus the pre-2015 gate if the branch is A. Stop after the branch. End the "beat SPMO" line and restate the goal as "best return subject to 30% drawdown, against static SPMO at matched drawdown".
- **Q6: if every candidate fails.** Keep v1.6 live until the user decides. Put to the user, side by side:
  - hold SPMO at 100% (−30.9% in-window, outside the limit);
  - hold SPMO at about 85-90% plus cash (inside the limit in-window, Sharpe unchanged; needs the ETF rule, position-count and max-weight changes, plus order splitting);
  - keep v1.6 (inside the limit, Sharpe 0.51).

  State plainly that a 2008 repeat would breach 30% under all three.
- **Q1:** my Round 1 reason for #1, that it has a mechanism which cuts exposure, still holds mechanically. Its cost in-window is now shown to be high (item 16; the operator's exposure path), and its in-window drawdown benefit is not unique, since static scaling gets the same headroom. Of #1 and #2, #1 remains the better *test*, but only after the user's answer and only against the static line.
- **Q4:** defer to the data seat. Use FF3 or market-only residuals, and refetch prices to about 2012-10 rather than shortening the regression window.
