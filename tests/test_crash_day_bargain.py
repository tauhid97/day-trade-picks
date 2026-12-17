"""Offline checks for the Crash Day Bargain skill: python -m tests.test_crash_day_bargain"""
import pandas as pd

from screener.simulate import simulate

NY = "America/New_York"


def _bars(date, open_, close, low=None):
    idx = pd.date_range(f"{date} 09:30", f"{date} 15:55", freq="5min", tz=NY)
    df = pd.DataFrame({"Open": float(open_), "High": float(open_), "Low": float(open_), "Close": float(open_),
                       "Volume": 1.0}, index=idx)
    if low is not None:
        df.iloc[10, df.columns.get_loc("Low")] = low
    df.iloc[-1, df.columns.get_loc("Close")] = close
    df["High"] = df[["Open", "High", "Close"]].max(axis=1)
    df["Low"] = df[["Open", "Low", "Close"]].min(axis=1)
    return df


def test_crash_day_bargain():
    """Crash Day Bargain: SPY opens 1%+ DOWN -> buy the one watched stock that opened down the most (4%+)
    at the 9:30 open, sell at 3:55 PM the same day, 10% Safety. Practice. Skips if late (after 9:45)."""
    import os
    import screener.config as C
    from screener import live, plain
    from screener.bots import teacher
    from screener.skills import load_skills, crash_day_bargain as cb
    assert cb.SKILL["weather"] == [] and cb.SKILL["name"] in [s["name"] for s in load_skills()]
    assert cb.SKILL["params"] == {"min_spy_gap_pct": 1.0, "min_stock_gap_pct": 4.0, "stop_pct": 10.0,
                                  "hold_days": 1, "latest": "09:45"}
    # crash morning? only when SPY opens 1%+ DOWN (a big UP open doesn't count)
    assert cb.crash(500.0, 494.0) and cb.crash(500.0, 495.0) and not cb.crash(500.0, 496.0)
    assert not cb.crash(500.0, 510.0) and not cb.crash(None, 494.0) and not cb.crash(500.0, None)
    # choose: the biggest gap-down of 4%+, never SPY/QQQ, skipping missing prices
    prev = {"AAA": 100.0, "BBB": 100.0, "CCC": 100.0, "SPY": 500.0, "QQQ": 400.0, "DDD": 100.0}
    opens = {"AAA": 95.0, "BBB": 88.0, "CCC": 97.0, "SPY": 400.0, "QQQ": 300.0, "DDD": None, "EEE": 50.0}
    assert cb.choose(opens, prev) == ("BBB", -0.12)
    assert cb.choose({"AAA": 97.0, "CCC": 96.5}, prev) is None                  # nobody down 4%+
    # the pick
    day = "2026-12-14"
    now = pd.Timestamp(f"{day} 09:33", tz=NY)
    pk = cb.make_pick("BBB", 88.0, -0.12, -0.013, now, "practice")
    assert pk["ticker"] == "BBB" and pk["order_type"] == "at_open" and pk["entry"] == 88.0 and pk["stop"] == 79.2, pk
    assert pk["published_at"] == pd.Timestamp(f"{day} 09:30", tz=NY).isoformat() and pk["hold_days"] == 1, pk
    assert pk["date"] == day and pk["target"] is None and pk["setup"] == "Crash Day Bargain", pk
    assert "12.0%" in pk["reason"] and "1.3%" in pk["reason"], pk["reason"]
    # grading: bought at the open, sold at 3:55 PM; 10% Safety
    r = simulate(pk, _bars(day, 88.0, 91.0))
    assert r["status"] == "eod" and r["exit_price"] == 91.0 and r["exit_time"] == "15:55", r
    r = simulate(pk, _bars(day, 88.0, 85.0, low=79.0))
    assert r["status"] == "stop" and r["exit_price"] == 79.2, r
    # plain words + teacher
    text = "\n".join(plain.pick_lines(1, pk))
    assert "9:30 AM open" in text and "sell at 3:55 PM ET" in text, text
    assert plain.nick(cb.SKILL["name"]) == "Crash Bargain (Crash Day Bargain)"
    assert teacher.WATCH_OUT.get(cb.SKILL["name"]) and "1%" in teacher.explain(cb.SKILL)
    # morning job: one practice pick on a crash morning; never twice; skips calm/late days; retries if no 9:30 bar
    C.PICKS_FILE = "/tmp/dtp_cb_picks.csv"
    if os.path.exists(C.PICKS_FILE):
        os.remove(C.PICKS_FILE)
    sent = []
    bars = {"SPY": _bars(day, 494.0, 495.0), "AAA": _bars(day, 95.0, 96.0), "BBB": _bars(day, 88.0, 90.0)}
    msg = cb.morning(now, bars=bars, prev=prev, send=sent.append)
    assert msg and len(sent) == 1 and "PRACTICE" in sent[0] and "$BBB" in sent[0] and "$88.00" in sent[0], sent
    assert cb.morning(now, bars=bars, prev=prev, send=sent.append) == "" and len(sent) == 1
    df = live.load_picks()
    assert len(df) == 1 and df.iloc[0]["setup"] == "Crash Day Bargain" and df.iloc[0]["ticker"] == "BBB", df
    os.remove(C.PICKS_FILE)
    calm = {**bars, "SPY": _bars(day, 498.0, 499.0)}                                   # SPY only -0.4%
    assert cb.morning(now, bars=calm, prev=prev, send=sent.append) == ""
    small = {"SPY": bars["SPY"], "AAA": _bars(day, 97.0, 98.0)}                         # crash, but no 4% faller
    assert cb.morning(now, bars=small, prev=prev, send=sent.append) == ""
    assert cb.morning(pd.Timestamp(f"{day} 09:50", tz=NY), bars=bars, prev=prev, send=sent.append) == ""
    assert cb.morning(pd.Timestamp("2026-12-12 09:33", tz=NY), bars=bars, prev=prev, send=sent.append) == ""
    assert cb.morning(now, bars={"SPY": bars["SPY"].iloc[:0], "BBB": bars["BBB"]}, prev=prev, send=sent.append) is None
    assert len(sent) == 1 and not os.path.exists(C.PICKS_FILE)
    # runs inside the 9:30 gapday job, next to Market Gap Day
    assert "crash_day_bargain.morning" in open("main.py").read()
    print("crash day bargain OK")


if __name__ == "__main__":
    test_crash_day_bargain()
