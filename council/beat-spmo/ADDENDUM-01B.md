# ADDENDUM 01B: corrections to DOSSIER 01

**Wins over DOSSIER-01-beat-spmo.md and earlier addenda where they conflict.** Corrections and
measurements only. No member's position, vote or reasoning appears here.

Items are numbered on from ADDENDUM-01A (items 1-13). This addendum records the verifier's second pass on claims made in the Round 1 reports (VERIFICATION.md §1b, V41-V97; 57 of 57 checked). It also corrects two of the verifier's own first-pass verdicts.

## 14. What the earlier "vol target" and "residual momentum" tests actually were (refines item 2)

- **Claim checked:** #1 and #2 "have already been tested in this project and lost" (skeptic seat).
- **Correct:** the cited tests exist and lost, but neither was the candidate as specified.
  - `strategy_tests.md` variant 9 applied a 20% vol target to the agent's own equity curve (30-95% invested). No SPMO was involved. It ran in the agent engine (Standard v1 rules), on the PIT S&P 500+400, from 2015-01 to 2026-09.
  - Variant 14 used a market-only residual (SPY beta estimated over the same 231-day 12-1 window, no sector term, no FF3) inside the same roughly 18-name engine: Sharpe 0.33 vs 0.42.
  - The H1 signal test used the same market-only residual on today's (survivorship-biased) universe.
  - `research/REPORT.md` places both results inside the rebalance-timing noise band.
- **Source:** V43; `research/results/strategy_tests.md`; `research/REPORT.md` §5.
- **Found by:** skeptic seat (citation); verifier (scope).
- **Matters because:** whether #1 and #2 are re-tests.

## 15. Cederburg et al. (2020): momentum is the exception (revises item 13 and V29)

- **Correct:**
  - Across 103 equity strategies, vol-managed versions do not systematically beat the unmanaged ones out of sample.
  - **Momentum is the exception.** Vol management improved all 9 momentum strategies (5 significantly), and the real-time momentum result is significant at 1%.
  - For the **market factor** the real-time vol-managed result is worse (Sharpe 0.42 vs 0.46).
  - Every case is a long-short or factor portfolio scaled with leverage, not a long-only ETF capped at 1.0x.
- **Source:** V29 (revised), full text of Cederburg, O'Doherty, Wang & Yan (2020), JFE 138(1).
- **Found by:** risk seat (the momentum exception); statistician and skeptic seats (no systematic gain overall); verifier (both settled as accurate).
- **Matters because:** #1's rationale. SPMO has a monthly correlation of 0.85 with SPY (F4), so it sits between "momentum" and "market".

## 16. SPMO's own volatility terciles, and the momentum factor after 2012

- **Confirmed:** SPMO's next-month Sharpe by lagged 63-day vol tercile, 2015-10 to 2026-09, is 0.95 / 0.56 / 1.46 (low / mid / high), with the high-vol third best. From 2018 on (clear of the stale 2015-17 prices) it is 1.14 / 0.24 / 1.45, so the stale prices do not drive the pattern.
- **Misleading as stated:** "the momentum-factor vol pattern is gone in 2012-2026" (0.44 / −0.26 / 0.53) reproduces only with tercile cut-offs set within that period. With full-sample cut-offs, 2012-26 gives 0.63 / 0.05 / 0.18, so low-vol months still beat high-vol months.
- **Correct:** MTUM's terciles are 1.26 / 0.12 / 1.20, not 1.38 / −0.07 / 1.26 (V47). Same U-shape.
- **Source:** V45-V49; recomputed from `etfs.pkl` and the French momentum file.
- **Found by:** researcher and skeptic seats (SPMO terciles); verifier (cut-off sensitivity, MTUM).
- **Matters because:** #1's mechanism.

## 17. Paired Sharpe-difference standard error (revises item 10)

- **Correct:**
  - The paired SE at ρ 0.95 is about 0.10: √(2(1−ρ)/T) gives 0.096, and the MTUM-SPMO block bootstrap gives 0.089. That is not the 0.13 that item 10 carried from the verifier's first pass.
  - The researcher's 0.17 (ρ 0.90) and 0.08 (ρ 0.98) use annual sampling. With monthly or daily data they are 0.14 and 0.06.
  - A 0.05 gap is still about 0.5 SE at ρ 0.95. t = 2 on a true 0.05 gain needs about 160 years at ρ 0.95 and about 32 years at ρ 0.99.
  - Daily Mertens SE of SPMO's 11-year Sharpe: 0.307.
- **Source:** V34 (revised), V55, V56.
- **Found by:** statistician seat; verifier.
- **Matters because:** Q2.

## 18. Deflated Sharpe does not bind against SPMO (confirms item 13)

- **Correct:** the hurdle is SR0 = 0.185 (N = 292, V = 0.0041). SPMO's own deflated-Sharpe probability under `evaluation.sharpe_stats` is **98.5%**. The test compares a strategy's Sharpe with the hurdle, not with SPMO.
- **Source:** V58-V59.
- **Found by:** statistician and skeptic seats.
- **Matters because:** Q2.

## 19. Which designs fit the mandate depends on the number of names held

- **Correct:**
  - A 15-20-name stock picker (base mandate) fits #2, #3 and #5. So does an 8-10-names-per-tranche picker (live v1.6: weights 4-16%, 20% order cap, sectors up to 50%).
  - A round-5-style 100-name form breaks the maximum position count and the minimum weight.
  - The dossier never specified the number of names.
  - #1 and #4 break the ETF exclusion under any mode (item 4).
- **Source:** V93-V94; `mandate.yaml`, `risk_modes.yaml`.
- **Found by:** researcher seat (100-name form); operator and risk seats (mandate form); verifier (settled as both true).
- **Matters because:** Q3, and the "rebuild penalty" (F7: the 100-name SPMO-style rebuild trails SPMO by about 0.10 Sharpe).

## 20. Operator's code findings: all confirmed (confirms item 13)

- **Correct:**
  - Any buy above the mode's order cap raises `SystemExit` and aborts every order in the run (`trade_alpaca.py`). No order-splitting logic exists.
  - The quality screen runs live only: `strategy.py:535` calls `decide` without `candidate_ok`.
  - The live job loads 550 days of prices, and `data.load_prices` never checks that the cache reaches the requested start date.
  - First live fills (15 orders, 1 session) averaged +1.08% vs the close and +0.34% vs the open, against a 0.15% budget. n = 1 session.
- **Source:** V60-V68.
- **Found by:** operator seat.

## 21. Data seat's coverage and source findings: confirmed (confirms item 13)

- **Correct:**
  - S&P 500 member price coverage is 78% (2015), rising to 97-98% (2025). 300 of 1,425 ever-members have no price.
  - AVB, EA, EQR, LEG and WBS each have a single price, dated Aug 2026.
  - The SEC frames API returns no filing date. The revenue tags switched with ASC 606 (`SalesRevenueNet` 2,085 → 1 filer; `RevenueFromContract…` 32 → 3,052).
  - `round6_cik.pkl` covers 14 of 697 S&P 400-only names.
  - XLRE launched 2015-10-07; XLC 2018-06-18.
  - **Not checked:** GrossProfit tagged for 37% of S&P 500 members in 2019 (V73).
- **Source:** V69-V80.
- **Found by:** data seat.

## 22. Residual-momentum beta claim does not reproduce

- **The report said:** the median beta of the residual top 100 is 1.08, vs 1.04 for SPMO-style picks (researcher seat).
- **Correct:** with 36-month monthly CAPM betas the verifier gets **1.03 vs 1.04**. The researcher's beta definition was not stated, so the claim is unsupported as made.
  - The overlap figures **do** reproduce: residual vs SPMO-style top 100 is 68% (market-only) and 56% (with sector); top 20 is 45-50% (market-only) and 35% (with sector).
- **Source:** V81, V83-V84.
- **Found by:** verifier.
- **Matters because:** whether #2's long-only version differs from SPMO-style picks in risk, not only in names.

## 23. Risk seat's drawdown facts: confirmed

- **Correct:**
  - v1.6 per-schedule worst drawdowns are −28.1% to −29.1% (the dossier's −29.6% upper figure is from a different run; V85).
  - Under the mandate ladder's high-water-mark reset, drawdown from the original peak can exceed 30%: Focused T4 with the ladder reached −34% to −42%.
  - SPY's 2008 63-day vol first crossed 25% at a −22.1% drawdown (2008-09-18).
  - The risk seat's FF momentum vol-scaling replication reproduces: Sharpe 1927-2011 0.49 → 0.79; 2012-26 0.18 → 0.24.
  - "−40.8% from the 2018 peak" is sourced only to a memory file (UNVERIFIED, V87).
- **Source:** V85-V92.
- **Found by:** risk seat.

## 24. Literature cited in Round 1

- **Confirmed:**
  - Martineau (2022, Critical Finance Review): post-earnings-announcement drift essentially gone for large caps by 2006.
  - Israel & Moskowitz (2013): about half of momentum profits come from the long side.
  - Hanauer & Windmüller (2023): idiosyncratic momentum is among the best enhanced momentum variants.
  - S&P 500 additions require positive trailing GAAP net income, at addition only. That is not the gross profitability #3 ranks on.
- **Unverified:** the "about half the volatility" attribution to Blitz, Hanauer & Vidojevic (2020) (V88); the 12% target in Barroso & Santa-Clara (V92).
- **Source:** V88-V97.

## 25. Minor

- SPMO's 63-day vol is above 18% on **38.2%** of days, not 37% (V82).

## Disagreements recorded, not adjudicated

1. **#2 residual model: market + sector, or FF3 / market-only.**
   - Confirmed on both sides: sector labels are today's Yahoo sectors, not point-in-time. FF3 is not on disk; it is free, with a 1-2 month lag. The sector version overlaps less with SPMO-style picks (top-20 overlap 35% vs 45-50%).
   - The published design (Blitz, Huij & Martens 2011) uses FF3.
   - Researcher seat: sector. Data seat: FF3 or market-only.
2. **How to read #1's mechanism.**
   - SPMO's own high-vol months were its best (researcher, skeptic).
   - The long-short momentum factor's pre-2015 history shows the classic pattern (statistician).
   - Cederburg et al. find momentum the exception, while the market factor is worse (risk).
   - The 2020 vol path cut exposure during the fall and held about 30% through the rebound (operator, researcher, risk).
   - All the numbers reproduce. Which history applies to a long-only, 1.0x-capped SPMO overlay is not settled by any source.

## Standing instruction

Check this record too. Report anything further, and prefer checking a source or running the
analysis over arguing about it.
