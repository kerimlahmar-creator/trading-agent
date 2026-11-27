"""Round 4 experiments (2026-10-01): the last three ideas on the 2026-10-01 list, graded against Focused, 4 tranches on
round 1's bar and frozen data (journey/journey.yaml, "Round 4 pre-registered"). Uses round 3's grading.

  #5  r4_open_fills  orders fill at the next open instead of the next close (prices what trading near the close is worth)
  #7  r4_seven       seven stocks per tranche (entry top 15, hold to 30)
  #8  r4_inv_vol     new positions sized by inverse volatility

  .venv/bin/python research/round4.py schedules|walkforward|trials NAME   /   .venv/bin/python research/round4.py grade
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import round1 as R1  # noqa: E402
import round3 as R3  # noqa: E402

R3.ROUND, R3.OUT = 4, R3.RESULTS / "round4"
R3.VARIANTS = ["r4_open_fills", "r4_seven", "r4_inv_vol"]
R3.TITLE = "execution timing (#5), concentration (#7) and volatility sizing (#8)"

if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    {"schedules": lambda: R1.cmd_schedules(args or [R3.BASELINE] + R3.VARIANTS, out=R3.OUT),
     "walkforward": lambda: R1.cmd_walkforward(args[0], out=R3.OUT),
     "trials": lambda: R1.cmd_trials(args[0], out=R3.OUT),
     "grade": R3.cmd_grade}[cmd]()
