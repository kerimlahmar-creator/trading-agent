# The research lab: how it runs on its own

Set up 2026-10-01 at the user's request ("brainstorm, hypothesize, backtest and document strategies without me giving
the green light every time"). The nightly scheduled task `research-lab-nightly` follows this file. The user chose:
**Heavy** budget, **free brainstorming** within the lab rules, and **forward test + notify** when an idea passes.

## Goal

Find out, honestly, whether any long-only systematic idea beats SPMO (the fund running the same momentum idea) after
costs. Most rounds will fail; a well-documented failure is a valid result. The live agent (v1.6) is not this lab's to
change.

## Budget (Heavy)

- At most **3 rounds per nightly run**. One round = one idea: pre-registration, gate, window if the gate passes, results.
- Before each round, read plan usage (`mcp__ccd_session_mgmt__get_usage`). **Don't start a round** if the weekly
  all-models limit is at or above **75%** used, or the 5-hour limit at or above **80%**. If usage can't be read, run at
  most 1 round.
- At most **6 backtest runs per round** (gate, window, data-fix re-runs, diagnostics, sensitivity checks all count).
  No parameter sweeps to find a passing setting: one pre-registered configuration per idea.
- Record usage before and after every round in `research/lab/lab_log.yaml`.

## Never (without the user asking in chat)

- Change what the paper account trades: `risk_modes.yaml` (`active`), `mandate.yaml`, `strategy.yaml`, `strategy.py`,
  `trade_alpaca.py`, `tranche_ledger.py`, `broker*.py`, `paper*.py`, `data.py`, `modes.py`, `tests/`, the scheduled
  tasks, `broker_state/`, `reports_alpaca/`, a KILL_SWITCH file. Also account B (the second paper account, added
  2026-10-02): `trade_alpaca_b.py`, `insider_founder/`, `broker_state_b/`, `reports_alpaca_b/`, `KILL_SWITCH_B`.
- Place, cancel or simulate orders on Alpaca, or read the Alpaca keys.
- Edit an existing research round's script or results (except a same-night bug fix to tonight's own round, logged).
- Pay for data, create accounts, use API keys, or send the user's email anywhere. Free sources only: yfinance, the Ken
  French data library, data.sec.gov (User-Agent "MomentumAgentResearch/1.0 personal research script", no email),
  FRED's public CSV endpoint, Wikipedia.
- Delete files.

Allowed writes: new `research/roundNN.py`, new `research/data/roundNN_*` and `research/data/french/*` files, new
`backtest_results/roundNN*` files, `research/lab/*`, `journey/journey.yaml` (new entries, `trials`, lab backlog items),
`journey/dashboard.html` (only via `journey.py`), `proposals/` (new files), and the memory files.

## What makes an idea eligible

1. A mechanism not already tested (check `research/lab/tested_ideas.md` and the journey). A tweak of a failed idea is
   not new; a different economic reason is.
2. Long-only, implementable by a retail account at the project's 0.15% per side, with free data.
3. An out-of-window gate: data before 2015-10 (or otherwise outside 2015-10..2026-09) on which the idea can be tested
   first. No gate data, not eligible.
4. A one-paragraph "why it might work" with a source (paper, known anomaly, or this project's own findings).

## One round, step by step

1. Pick the idea. Write the pre-registration entry in `journey/journey.yaml` **and save it before computing any
   result**: rule, gate period and bar, window bar, what is info only, planned trials. Standard bars (adapt only in
   the pre-registration):
   - Gate: beats the right out-of-window comparison by Sharpe >= +0.05 with a worst drawdown no deeper (plus a
     per-half or significance check where the data is long enough).
   - Window, 2015-10-13..2026-09-29, vs SPMO, decision days 1-5 (`research/round5.py` tools): median Sharpe >= SPMO's
     + 0.05, higher on >= 4 of 5 schedules, median worst drawdown no deeper; all again through 2025-12-31.
2. Write `research/roundNN.py` in the style of rounds 7-11 (`run` command, writes `backtest_results/roundNN.{json,md}`).
   Reuse round1/round5/round8/round9 helpers and the frozen inputs (`research/data/round1_inputs.pkl`).
3. Run the gate. **If the gate fails, stop**: no window run.
4. If it passes, run the window once.
5. Sanity-check before believing anything striking (CAGR > 30%, Sharpe > 1.2, or a pass): extreme single-day
   returns, one stock's share of the profit, opens vs closes (round 11's GR opens were 10x the close), stale prices,
   survivorship. If data is fixed, keep the as-run result in the report and say so. The fix doesn't rescue a verdict
   unless the same rule and bar pass on clean data.
6. Log the results entry (numbers, what it says, `impact: None on trading. Trials A -> B`). Raise `trials.count` by
   every backtest run, and add the round to `trials.note`. Add the idea to `tested_ideas.md`.
7. Rebuild and republish (once per night, after the last round): `.venv/bin/python journey.py`, then Artifact `read`
   https://claude.ai/artifact/4teWz5Y9mZKYcK5x2USC7t and publish `journey/dashboard.html` with that `url`.

## When an idea passes both tests

- Report the deflated Sharpe at the current trial count (`research/stats_utils.py` `sharpe_stats(r, n_trials=...,
  var_trials_sr=...)`, using `trials.count` and `trials.sharpe_variance` from the journey).
- Write `proposals/YYYY-MM-DD-rNN-candidate.md` (what it is, evidence, risks, what a switch would involve).
- Start a forward test: `research/lab/forward/rNN.py update` appends one row per new trading day (date, candidate
  return, SPMO return) to `research/lab/forward/rNN.csv`, using only prices after the pass date and the rule exactly as
  pre-registered. Add it to `forward_tests` in `lab_log.yaml`. Every nightly run updates every forward test first.
- Notify the user (PushNotification if available). Never switch the live account.

## Forward tests of failed ideas (user's choice)

The user can ask to forward-test an idea whose gate failed (first case: r22, small-cap momentum, 2026-10-02). It's
tracked like a passed idea (listed in `forward_tests`, updated first every night), but it is not a pass. It needs no
proposal or deflated Sharpe, gets no notification except for data problems, and is judged only at its pre-registered
checkpoints. Report its running numbers in the run's final message as "r22 (failed idea, tracked at the user's
request)".

## Notifications

Only for: a pass, a data or code problem the run couldn't resolve, or a guardrail stop that needs the user. Otherwise
the run's final message and the dashboard are the record.
