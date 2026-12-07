"""Offline checks for the Market Gap Day skill: python -m tests.test_market_gap_day"""
import pandas as pd

from screener.simulate import simulate

NY = "America/New_York"


def _bars(date, open_, close, low=None, high=None):
    """One trading day of 5-minute bars from 9:30: opens at open_, last bar closes at close."""
    idx = pd.date_range(f"{date} 09:30", f"{date} 15:55", freq="5min", tz=NY)
    df = pd.DataFrame({"Open": float(open_), "High": float(open_), "Low": float(open_), "Close": float(open_),
                       "Volume": 1.0}, index=idx)
    if low is not None:
        df.iloc[10, df.columns.get_loc("Low")] = low
    if high is not None:
        df.iloc[11, df.columns.get_loc("High")] = high
    df.iloc[-1, df.columns.get_loc("Close")] = close
    df["High"] = df[["Open", "High", "Close"]].max(axis=1)
    df["Low"] = df[["Open", "Low", "Close"]].min(axis=1)
    return df


def test_market_gap_day():
    """Market Gap Day: SPY opens 1%+ away from yesterday's close -> buy QQQ at the 9:30 open,
    sell at 3:55 PM the same day, 5% Safety. Practice. Skips if the morning run is late (after 9:45)."""
    import os
    import screener.config as C
    from screener import live, plain
    from screener.bots import teacher
    from screener.skills import load_skills, market_gap_day as mg
    # the signal: up or down 1%+ counts, smaller gaps don't
    assert mg.gap(500.0, 506.0) == 0.012 and mg.signal(500.0, 506.0)
    assert mg.signal(500.0, 494.0) and not mg.signal(500.0, 497.0) and not mg.signal(500.0, 504.9)
    assert not mg.signal(None, 506.0) and not mg.signal(500.0, None)
    assert mg.SKILL["weather"] == [] and mg.SKILL["name"] in [s["name"] for s in load_skills()]
    assert mg.SKILL["params"] == {"min_gap_pct": 1.0, "stop_pct": 5.0, "hold_days": 1, "latest": "09:45"}
    # the pick
    day = "2026-12-07"
    pk = mg.make_pick(400.0, 0.012, pd.Timestamp(f"{day} 09:32", tz=NY), "practice")
    assert pk["ticker"] == "QQQ" and pk["order_type"] == "at_open" and pk["entry"] == 400.0 and pk["stop"] == 380.0, pk
    assert pk["published_at"] == pd.Timestamp(f"{day} 09:30", tz=NY).isoformat() and pk["hold_days"] == 1, pk
    assert pk["date"] == day and pk["target"] is None and "UP 1.2%" in pk["reason"], pk
    assert "DOWN 1.5%" in mg.make_pick(400.0, -0.015, pd.Timestamp(f"{day} 09:32", tz=NY), "practice")["reason"]
    # grading: bought at the open, sold at 3:55 PM the same day
    r = simulate(pk, _bars(day, 400.0, 404.0))
    assert r["status"] == "eod" and r["fill_price"] == 400.0 and r["exit_price"] == 404.0 and r["exit_time"] == "15:55", r
    assert r["days_held"] == 1 and r["pct_return"] > 0, r
    r = simulate(pk, _bars(day, 400.0, 396.0, low=379.0))         # fell through the Safety price
    assert r["status"] == "stop" and r["exit_price"] == 380.0, r
    r = simulate(pk, _bars(day, 400.0, 396.0).iloc[:0])             # no prices yet: still holding
    assert r["status"] == "open", r
    # plain words
    text = "\n".join(plain.pick_lines(1, pk))
    assert "9:30 AM open" in text and "sell at 3:55 PM ET" in text and "next trading day" not in text, text
    assert "buy at the open" in plain.practice_line(1, pk)
    assert plain.nick(mg.SKILL["name"]) == "Market Gap Day (Gap Day QQQ)"
    assert teacher.WATCH_OUT.get(mg.SKILL["name"]) and "1%" in teacher.explain(mg.SKILL)
    # morning job: saves one practice pick and tells Boss; never twice; skips small gaps, late runs, missing data
    C.PICKS_FILE = "/tmp/dtp_mg_picks.csv"
    if os.path.exists(C.PICKS_FILE):
        os.remove(C.PICKS_FILE)
    sent = []
    spy, qqq = _bars(day, 506.0, 508.0), _bars(day, 400.0, 402.0)
    now = pd.Timestamp(f"{day} 09:32", tz=NY)
    msg = mg.morning(now, spy=spy, qqq=qqq, prev_close=500.0, send=sent.append)
    assert msg and len(sent) == 1 and "PRACTICE" in sent[0] and "$QQQ" in sent[0] and "$400.00" in sent[0], sent
    assert mg.morning(now, spy=spy, qqq=qqq, prev_close=500.0, send=sent.append) == "" and len(sent) == 1
    df = live.load_picks()
    assert len(df) == 1 and df.iloc[0]["setup"] == mg.SKILL["name"] and df.iloc[0]["order_type"] == "at_open", df
    os.remove(C.PICKS_FILE)
    assert mg.morning(now, spy=_bars(day, 503.0, 503.0), qqq=qqq, prev_close=500.0, send=sent.append) == ""   # only 0.6%
    late = pd.Timestamp(f"{day} 09:52", tz=NY)
    assert mg.morning(late, spy=spy, qqq=qqq, prev_close=500.0, send=sent.append) == ""                    # too late
    assert mg.morning(now, spy=spy.iloc[:0], qqq=qqq, prev_close=500.0, send=sent.append) is None          # no bar yet: retry
    assert len(sent) == 1 and not os.path.exists(C.PICKS_FILE)
    # the Bot clock runs the gap check on weekdays between 9:25 and 9:45 (and it can be run by hand)
    clock = open(".github/workflows/clock.yml").read()
    assert 'python main.py gapday' in clock and '"09:25"' in clock and '"09:45"' in clock
    assert "gapday" in open(".github/workflows/daily.yml").read().split("options:")[1].split("\n")[0]
    print("market gap day OK")


if __name__ == "__main__":
    test_market_gap_day()
