"""Offline unit tests for insider_founder/daily.py (no network, no trades; stand-ins for the commands it runs).

Run from the project folder:  .venv/bin/python tests/test_daily.py
"""
import fcntl
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

# The tests use a copy of daily.py in a temp folder, next to stand-ins for the scripts it starts. And they leave the
# project folder, so that not even a daily.py that forgets its folder could start the real scripts.
PROJECT = Path(__file__).resolve().parents[1]
tmp = tempfile.TemporaryDirectory()
ROOT = Path(tmp.name).resolve()
DATA = ROOT / "insider_founder" / "data"
DATA.mkdir(parents=True)
shutil.copy(PROJECT / "insider_founder" / "daily.py", ROOT / "insider_founder")
os.chdir(DATA)
sys.path.insert(0, str(ROOT / "insider_founder"))
import daily as D  # noqa: E402

UPDATE, FETCH = "insider_founder/sec_form4.py update", "insider_founder/rnd.py fetch"
BUILD, TRADE = "insider_founder/signals.py build", "trade_alpaca_b.py"
D.AGENT = ROOT / "LaunchAgents" / D.AGENT.name
D.AGENT.parent.mkdir()
STARTED = ROOT / "started.txt"
for script in (UPDATE, FETCH, BUILD, TRADE):
    (ROOT / script.split()[0]).write_text(
        "import pathlib, sys, time\n"
        f"name = {script.split()[0]!r}\n"
        f"with open({str(STARTED)!r}, 'a') as f:\n    f.write(' '.join([name, *sys.argv[1:]]) + '\\n')\n"
        "act = pathlib.Path(__file__).with_suffix('.act')\n"
        "exec(act.read_text() if act.exists() else '')\n")
fails = 0


def expect(name, cond):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + name)


def start(new_day=True, online=True, months_old=(), **acts):
    """One start of the daily run: (its result, the commands it started, the newest log, the notifications).
    `acts` is what a stand-in does, `months_old` the monthly files that are from an earlier month."""
    if new_day:
        shutil.rmtree(D.LOGS, ignore_errors=True)
    STARTED.write_text("")
    for f in ("rnd_frames.pkl", "shares_frames.pkl"):
        (DATA / f).touch()
        if f in months_old:
            os.utime(DATA / f, (time.time() - 32 * 86400,) * 2)
    for script in (UPDATE, FETCH, BUILD, TRADE):
        act = (ROOT / script.split()[0]).with_suffix(".act")
        act.write_text(acts.get(act.stem, ""))
    real, told = subprocess.run, []

    def run(cmd, **kw):
        if cmd[0] == "osascript":
            return told.append(cmd[-1])
        return real(cmd, **kw)
    answer = urllib.error.HTTPError("", 404, "no such page", {}, None) if online else urllib.error.URLError("offline")
    with mock.patch.object(D.subprocess, "run", run), mock.patch.object(D.time, "sleep"), \
            mock.patch.object(D.urllib.request, "urlopen", side_effect=answer):
        result = D.run()
    return result, STARTED.read_text().splitlines(), max(D.LOGS.glob("*.log")).read_text(), told


# ---------------------------------------------------------------- the commands
result, started, log, told = start()
expect("every step works: update, build, trade, in this order", (result, started) == (0, [UPDATE, BUILD, TRADE]))
expect("every step works: the log says so, and there is no notification", log.endswith(" Finished\n") and not told)
result, started, *_ = start(new_day=False)
expect("a later start on the same day does nothing", (result, started) == (0, []))


class Tomorrow(date):
    @classmethod
    def today(cls):
        return date.today() + timedelta(days=1)


with mock.patch.object(D, "date", Tomorrow):
    _, started, *_ = start(new_day=False)
expect("the next day it runs again", started[:1] == [UPDATE] and started[-1] == TRADE)
_, started, *_ = start(months_old=["rnd_frames.pkl", "shares_frames.pkl"])
expect("first run of a month: new R&D data and share counts", started == [UPDATE, FETCH, BUILD + " --refresh", TRADE])
_, started, *_ = start(months_old=["shares_frames.pkl"])
expect("only the share counts are old: only they are new", started == [UPDATE, BUILD + " --refresh", TRADE])

# ---------------------------------------------------------------- a step fails
result, started, log, told = start(signals="sys.exit('No price from Yahoo for 1 stock: CCC.')")
expect("no new signal: the trader still runs, for the stop-losses", (result, started) == (1, [UPDATE, BUILD, TRADE]))
expect("no new signal: the log has the reason, and one notification names the step",
       "CCC." in log and "FAILED: " in log and len(told) == 1 and "signals.py failed" in told[0])
result, started, log, told = start(new_day=False)
expect("no new signal, but the trader has finished: a later start does nothing", (result, started, told) == (0, [], []))
result, _, log, told = start(trade_alpaca_b="sys.exit('KILL_SWITCH_B is present')")
expect("the trader stops: not finished",
       result == 1 and "KILL_SWITCH_B" in log and "Finished" not in log and "trade_alpaca_b.py failed" in told[0])
result, started, log, told = start(new_day=False)
expect("the trader stopped: the next start runs all steps, and finishes",
       (result, started) == (0, [UPDATE, BUILD, TRADE]) and log.endswith(" Finished\n") and not told)
expect("the trader stopped: the reason stays in the log", "KILL_SWITCH_B" in log)
result, _, log, told = start(trade_alpaca_b="print('  sell  AAA    $      0.00  ERROR APIError: refused')")
expect("an order that doesn't go through: not finished", result == 1 and "didn't go through: 1" in log
       and "Finished" not in log and "trade_alpaca_b.py failed" in told[0])
result, _, log, told = start(trade_alpaca_b="print('The monthly trades wait: no price for XYZ')")
expect("the monthly trades wait: not finished, and a notification", result == 1 and "FAILED: the monthly trades wait" in log
       and "Finished" not in log and "trade_alpaca_b.py failed" in told[0])
with mock.patch.object(D, "LIMIT", 2):
    result, started, log, _ = start(signals="print('half done'); time.sleep(30)")
expect("a step that hangs is stopped, and the next one runs",
       result == 1 and started[-1] == TRADE and "half done" in log and "timed out" in log)
shutil.rmtree(D.LOGS)
D.LOGS.mkdir()
with (D.LOGS / f"{date.today()}.log").open("a") as going_on:
    fcntl.flock(going_on, fcntl.LOCK_EX)
    try:
        start(new_day=False)
        refused = False
    except BlockingIOError:
        refused = not STARTED.read_text()
expect("a second run at the same time: an error, and it starts nothing", refused)

# ---------------------------------------------------------------- the SEC and the internet
lost = "print('XYZ: submissions failed (no answer)\\n' * {})"
result, _, log, told = start(sec_form4=lost.format(D.MAX_LOST + 1))
expect("the SEC gives no answer for many companies: a notification",
       result == 1 and f"no answer for {D.MAX_LOST + 1} companies" in log and "sec_form4.py failed" in told[0])
result, *_ = start(sec_form4=lost.format(D.MAX_LOST))
expect("the SEC gives no answer for a few: no failure, the next run gets them", result == 0)
result, started, log, told = start(online=False)
expect("no internet: starts nothing, and says so",
       (result, started) == (1, []) and "FAILED: no answer" in log and "connection to Alpaca failed" in told[0])

# ---------------------------------------------------------------- switching it on and off
def launchctl(works=True):
    def run(cmd, check=False):
        asked.append(cmd)
        if check and not works:
            raise subprocess.CalledProcessError(5, cmd)
    asked = []
    return mock.patch.object(D.subprocess, "run", run), asked


pretend, asked = launchctl()
with pretend:
    D.on()
    agent = plistlib.loads(D.AGENT.read_bytes())
    expect("on: loads it", asked == [["launchctl", "bootstrap", f"gui/{os.getuid()}", str(D.AGENT)]])
    asked.clear()
    D.off()
    expect("off: unloads and deletes it", not D.AGENT.exists()
           and asked == [["launchctl", "bootout", f"gui/{os.getuid()}/local.trading-agent.account-b"]])
expect("on: starts this daily.py on weekdays, at 12:32 PM and every two hours until 8:32 PM", agent == {
    "Label": "local.trading-agent.account-b",
    "ProgramArguments": ["/usr/bin/caffeinate", "-is", sys.executable, str(ROOT / "insider_founder/daily.py"), "run"],
    "StartCalendarInterval": [{"Weekday": day, "Hour": hour, "Minute": 32}
                              for day in (1, 2, 3, 4, 5) for hour in (12, 14, 16, 18, 20)],
    "StandardErrorPath": str(ROOT / "insider_founder" / "logs" / "daily.err")})
pretend, _ = launchctl(works=False)
with pretend:
    try:
        D.on()
        error = False
    except subprocess.CalledProcessError:
        error = True
expect("on: an error if macOS doesn't take it", error)

print(f"\n{'ALL PASSED' if not fails else f'{fails} FAILED'}")
sys.exit(1 if fails else 0)
