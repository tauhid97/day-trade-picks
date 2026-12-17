"""Proven-only team (Boss, 2026-12-17): python -m tests.test_proven_team

Long-tested skills (10+ year tests) play LIVE by Boss's choice until real results decide.
Chart-pattern skills need 10 real trades with good results to play live; the 2-month test alone can't promote.
Benching is unchanged (3 losing real trades are enough)."""
import json
import os

import pandas as pd


def _trades(name, n, r):
    return pd.DataFrame({"setup": name, "status": "target" if r > 0 else "stop", "r_multiple": r,
                         "published_at": [f"2026-11-{d:02d}" for d in range(1, n + 1)]})


def test_proven_team():
    import screener.config as C
    from screener.bots import guard
    assert C.LONG_TESTED == {"Gap Day QQQ", "IBS Bounce", "Turnaround Tuesday"}
    assert C.GUARD_PROMOTE_MIN_TRADES == 10
    for name in C.LONG_TESTED:
        assert C.BOSS_CHOICES.get(name) == "live", name
    assert "Crash Day Bargain" not in C.LONG_TESTED and "Crash Day Bargain" not in C.BOSS_CHOICES
    C.SKILL_STATUS_FILE, C.BACKTEST_SUMMARY_FILE = "/tmp/dtp_pt_status.json", "/tmp/dtp_pt_bt.csv"
    # today's team: live chart skills with under 10 real trades go back to practice; 10+ winning stay live
    json.dump({n: {"mode": "live", "why": "x", "since": "2026-11-01"}
               for n in ["Bull Flag", "Gap-Down Bounce", "NR7 Breakout", "Oversold Bounce"]}, open(C.SKILL_STATUS_FILE, "w"))
    pd.DataFrame([{"setup": "Bull Flag", "filled": 11, "avg_R": 0.34}]).to_csv(C.BACKTEST_SUMMARY_FILE, index=False)
    picks = pd.concat([_trades("Gap-Down Bounce", 7, 0.5), _trades("NR7 Breakout", 11, 0.5),
                       _trades("Oversold Bounce", 7, 0.0)])
    status, changes = guard.run(picks, "2026-12-17")
    for name in ["Bull Flag", "Gap-Down Bounce", "Oversold Bounce"]:
        assert status[name]["mode"] == "practice" and "10 real trades" in status[name]["why"], (name, status[name])
    assert status["NR7 Breakout"]["mode"] == "live", status["NR7 Breakout"]
    assert any("Bull Flag: LIVE -> PRACTICE" in c for c in changes), changes
    # long-tested skills play live from the start (Boss's choice) ...
    for name in C.LONG_TESTED:
        assert status[name]["mode"] == "live" and "10+ year" in status[name]["why"], (name, status[name])
    assert status["Crash Day Bargain"]["mode"] == "practice", status["Crash Day Bargain"]
    # ... go live again after 5 good real trades, but get benched by 3 losing ones like any skill
    assert guard.run(_trades("IBS Bounce", 5, 0.5), "2026-12-17")[0]["IBS Bounce"]["mode"] == "live"
    benched = guard.run(_trades("IBS Bounce", 3, -1.0), "2026-12-17")[0]["IBS Bounce"]
    assert benched["mode"] == "practice" and "Benched" in benched["why"], benched
    # a chart skill: 5 winning trades are not enough any more, 10 are
    assert guard.run(_trades("Downtrend Reversal", 5, 2.0), "2026-12-17")[0]["Downtrend Reversal"]["mode"] == "practice"
    assert guard.run(_trades("Downtrend Reversal", 10, 2.0), "2026-12-17")[0]["Downtrend Reversal"]["mode"] == "live"
    for f in (C.SKILL_STATUS_FILE, C.BACKTEST_SUMMARY_FILE):
        os.remove(f)
    print("proven team OK")


if __name__ == "__main__":
    test_proven_team()
