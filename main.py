"""Command center for the bot team.

  python main.py scan       # Scout + Weather: find today's picks, send to Boss (10:30-12:00 ET)
  python main.py grade      # Judge + Guard: grade picks after the close, then the Coach re-checks settings
  python main.py backtest   # Practice on the past + Coach ideas + Guard check (weekly)
  python main.py approve    # accept the Coach's latest suggestions
  python main.py hello      # send a test message to your Telegram
  python main.py report     # rebuild the track-record page
  python main.py auto       # picks the right job based on the time (used by the schedule)
  python main.py commands   # answer Boss's /status /picks /scoreboard /skills /lessons /teach messages (every ~15 min)
  python main.py study      # Study bot: learn from past charts (also runs every evening before grading)
  python main.py gapday     # Market Gap Day + Crash Day Bargain: waits for 9:31, checks SPY's opening gap (Bot clock, 9:30)
  python main.py headsup    # 9 AM Heads-Up: biggest premarket movers, info only (Bot clock, 9:00)
"""
import sys
import time

import pandas as pd

from screener import backtest, commands, live, plain, report
from screener import config as C
from screener.bots import coach, guard, headsup, hype, news, study, teacher
from screener.data import load_universe
from screener.skills import crash_day_bargain, low_close_bounce, market_gap_day, turnaround_tuesday
from screener.notify import to_boss


def weekly():
    trades, summary, prepared, intraday = backtest.run()
    msg = ["Boss, here's the weekly check-up.", ""]
    if len(summary):
        msg.append("Practice on the past (last ~2 months, hypothetical - not real trades):")
        for _, r in summary.iterrows():
            msg.append(f"- {plain.nick(r['setup'])}: {int(r['filled'])} trades, won {r['win_rate_pct']}%, "
                       f"total {plain.money(r['total_R'])} if you risked ${plain.RISK_DOLLARS} each")
        if "breadth" in trades:
            msg += ["", "Breadth bot [practice - info only, all skills, by market breadth]:"] + backtest.by_breadth(trades)
        msg += ["", "News bot [practice - info only, real picks so far, by news label]:"] + news.summary(live.load_picks())
        msg += ["", coach.run(prepared, intraday)]
    try:                             # 2 years of hourly prices: rough, but much longer than 2 months
        msg += ["", backtest.long_text(backtest.long_test())]
    except Exception as e:
        print("2-year test skipped:", e)
    msg += ["", study.lessons_text()]
    try:
        msg += ["", teacher.lesson(live.load_picks(), pd.Timestamp.now(tz="America/New_York"))]
    except Exception as e:
        print("Teacher skipped:", e)
    status, changes = guard.run(live.load_picks(), pd.Timestamp.now(tz="America/New_York").strftime("%Y-%m-%d"))
    msg += ["", guard.team_sheet(status)]
    text = "\n".join(msg)
    print(text)
    to_boss(text)
    report.build()


def evening():
    now = pd.Timestamp.now(tz="America/New_York")
    tickers = load_universe(C.UNIVERSE_FILE)
    for name, job in [("Hype snapshot", lambda: hype.snapshot(tickers, now.strftime("%Y-%m-%d"))),
                      ("News snapshot", lambda: news.snapshot(tickers, now))]:
        try:                         # tonight's Reddit buzz + headline mood, saved for the Study bot
            print(name, "saved for", job(), "stocks")
        except Exception as e:
            print(name, "skipped:", e)
    try:
        note = study.run()
    except Exception as e:           # a study hiccup must never stop the results being graded
        print("Study bot skipped:", e)
        note = ""
    try:                             # one tip from the Teacher rides along with the results
        note = (note + "\n\n" if note else "") + teacher.tip(live.load_picks(), now)
    except Exception as e:
        print("Teacher skipped:", e)
    live.grade(note=note); report.build()
    try:                             # Turnaround Tuesday: on red Friday + red Monday, buy QQQ at the close (practice)
        turnaround_tuesday.evening(now)
    except Exception as e:
        print("Turnaround Tuesday skipped:", e)
    try:                             # Low Close Bounce: QQQ closed near its day low -> buy at the close (practice)
        low_close_bounce.evening(now)
    except Exception as e:
        print("Low Close Bounce skipped:", e)
    try:                             # the Coach re-checks every skill's settings on the latest days
        intraday, daily = backtest.load_data()
        tip = coach.nightly(backtest.prepare(intraday, daily), intraday)
        if tip:
            to_boss("Boss, the Coach has a new idea tonight (nothing changes unless you approve it).\n\n" + tip)
    except Exception as e:
        print("Coach skipped:", e)


def gapday():
    """Early weekday run: wait for the 9:30 open, then check SPY's opening gap
    (Market Gap Day, and Crash Day Bargain on big DOWN opens)."""
    jobs = {"Market Gap Day": market_gap_day.morning, "Crash Day Bargain": crash_day_bargain.morning}
    while jobs:
        now = pd.Timestamp.now(tz="America/New_York")
        if now.weekday() >= 5 or now.strftime("%H:%M") > market_gap_day.SKILL["params"]["latest"]:
            print(f"{', '.join(jobs)}: nothing to do at {now:%a %H:%M} ET.")
            return
        if now.strftime("%H:%M") < "09:31":
            time.sleep(min(300, max(5, (now.normalize() + pd.Timedelta(hours=9, minutes=31) - now).total_seconds())))
            continue
        for name, job in list(jobs.items()):
            try:
                msg = job(now)
            except Exception as e:
                print(name, "hiccup:", e)
                msg = None
            if msg is not None:
                print(msg or f"{name}: nothing today.")
                del jobs[name]
        if jobs:
            time.sleep(60)         # today's 9:30 prices aren't in yet


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "auto"
    if cmd == "scan":
        live.scan(force="--force" in sys.argv)
    elif cmd == "grade":
        evening()
    elif cmd == "backtest":
        weekly()
    elif cmd == "approve":
        text = coach.approve(); print(text); to_boss(text)
    elif cmd == "hello":
        ok = to_boss(f"Hi Boss! Your {C.BRAND_NAME} bot is connected. Signals will arrive here.")
        print("Sent!" if ok else "Telegram secrets are missing - see README step 3.")
    elif cmd == "report":
        report.build()
    elif cmd == "commands":
        commands.handle()
    elif cmd == "gapday":
        gapday()
    elif cmd == "headsup":
        print(headsup.run(pd.Timestamp.now(tz="America/New_York")) or "Heads-Up: nothing to send right now.")
    elif cmd == "study":
        text = study.run(); print(text); to_boss(text)
    elif cmd == "auto":
        hm = pd.Timestamp.now(tz="America/New_York").strftime("%H:%M")
        if C.SCAN_TIME <= hm <= C.SCAN_WINDOW_END:
            live.scan()
        elif hm >= "16:10" or hm < "09:00":
            evening()
        else:
            print(f"Nothing scheduled at {hm} ET.")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
