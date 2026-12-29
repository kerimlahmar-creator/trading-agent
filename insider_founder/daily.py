"""Account B's daily run: new insider filings, then the signal, then the trades (paper money).

macOS starts it on weekdays at 12:32 PM, half an hour before the market closes, so it doesn't need Claude. It starts
again every two hours until 8:32 PM, but only until the trader has finished: once is enough for a day. Orders sent after
the close wait for the next open. If the Mac is asleep at 12:32, the run starts when it wakes up. Closing the lid pauses
a run. If a step fails or the monthly trades have to wait, a notification says so. insider_founder/logs/<date>.log has
everything that the steps print.

  .venv/bin/python insider_founder/daily.py on      start it on weekdays from now on
  .venv/bin/python insider_founder/daily.py off     don't start it any more
  .venv/bin/python insider_founder/daily.py run     run it now; does nothing if it has finished today

"on" and "off" also stop a run that is going on, so don't use them then.
"""
import fcntl
import os
import plistlib
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LOGS = HERE / "logs"
LABEL = "local.trading-agent.account-b"
AGENT = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
HOURS, MINUTE = (12, 14, 16, 18, 20), 32
LIMIT = 3600      # seconds for one step, because macOS starts no new run while an old one hangs
MAX_LOST = 45     # companies, of about 900. sec_form4.py leaves out those that the SEC gives no answer for


def from_this_month(name):
    path = HERE / "data" / name
    return path.exists() and f"{date.fromtimestamp(path.stat().st_mtime):%Y-%m}" == f"{date.today():%Y-%m}"


def steps():
    """Today's commands. The R&D data and the share counts are downloaded again once a month."""
    yield ["insider_founder/sec_form4.py", "update"]
    if not from_this_month("rnd_frames.pkl"):
        yield ["insider_founder/rnd.py", "fetch"]
    yield ["insider_founder/signals.py", "build"] + ([] if from_this_month("shares_frames.pkl") else ["--refresh"])
    yield ["trade_alpaca_b.py"]


def online():
    """Wi-Fi needs a moment after the Mac wakes up, so wait until the broker answers, up to 10 minutes."""
    for _ in range(30):
        try:
            urllib.request.urlopen("https://paper-api.alpaca.markets", timeout=10)
            return True
        except urllib.error.HTTPError:      # an answer, too
            return True
        except OSError:
            time.sleep(10)
    return False


def failure(step, log):
    """Run one command. Returns what went wrong, or None."""
    start = os.fstat(log.fileno()).st_size
    try:
        subprocess.run([sys.executable, "-u", *step], cwd=ROOT, stdout=log, stderr=log, timeout=LIMIT, check=True)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        return str(e)
    # Three kinds of trouble that the scripts only print.
    printed = Path(log.name).read_bytes()[start:]
    lost, refused = printed.count(b"submissions failed"), printed.count(b"  ERROR ")
    if lost > MAX_LOST:
        return f"the SEC gave no answer for {lost} companies"
    if refused:
        return f"orders that didn't go through: {refused}"
    return "the monthly trades wait" if b"The monthly trades wait: " in printed else None


def run():
    """All steps, also after one that failed: the trader checks the stop-losses without a new signal, too, and one that is
    too old only holds back the monthly trades. The other steps get what they missed on the next day. Returns how many
    steps failed."""
    LOGS.mkdir(exist_ok=True)
    path = LOGS / f"{date.today()}.log"
    failed = []
    with path.open("a", buffering=1) as log:
        # An error if a run is going on: two traders at once would overwrite each other's records.
        fcntl.flock(log, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if path.read_bytes().endswith(b" Finished\n"):
            return 0

        def note(text):
            log.write(f"{datetime.now():%H:%M:%S} {text}\n")

        note("Started")
        if online():
            for step in steps():
                note(" ".join(step))
                why = failure(step, log)
                if why:
                    note(f"FAILED: {why}")
                    failed.append(Path(step[0]).name)
            if not why:     # the last step, so the trader has finished
                note("Finished")
        else:
            note("FAILED: no answer from Alpaca, so nothing was started")
            failed.append("The connection to Alpaca")
    if failed:
        text = f"{' and '.join(failed)} failed. The reason is in {path.relative_to(ROOT)}."
        subprocess.run(["osascript", "-e", f'display notification "{text}" with title "Trading agent, account B"'],
                       timeout=60)
    return len(failed)


def off():
    if AGENT.exists():
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"])
        AGENT.unlink()


def on():
    off()
    LOGS.mkdir(exist_ok=True)
    AGENT.write_bytes(plistlib.dumps({
        "Label": LABEL,
        # caffeinate keeps an idle Mac awake during a run. Closing the lid still puts it to sleep.
        "ProgramArguments": ["/usr/bin/caffeinate", "-is", sys.executable, str(HERE / "daily.py"), "run"],
        "StartCalendarInterval": [{"Weekday": d, "Hour": h, "Minute": MINUTE} for d in range(1, 6) for h in HOURS],
        "StandardErrorPath": str(LOGS / "daily.err")}))
    subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(AGENT)], check=True)


if __name__ == "__main__":
    sys.exit({"on": on, "off": off, "run": run}[sys.argv[1]]())
