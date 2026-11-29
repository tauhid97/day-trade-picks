"""Offline checks for the Low Close Bounce skill: python -m tests.test_low_close_bounce"""
import pandas as pd

from screener.simulate import simulate

NY = "America/New_York"


def _day(date, high, close, low=None, open_=None):
    """One trading day of 5-minute bars: opens at open_, touches high and low, last bar closes at close."""
    idx = pd.date_range(f"{date} 09:30", f"{date} 15:55", freq="5min", tz=NY)
    low = low if low is not None else min(close, high) - 0.5
    open_ = open_ if open_ is not None else close
    df = pd.DataFrame({"Open": open_, "High": open_, "Low": open_, "Close": open_, "Volume": 1}, index=idx)
    df.iloc[5, df.columns.get_loc("High")] = high
    df.iloc[6, df.columns.get_loc("Low")] = low
    df.iloc[-1, df.columns.get_loc("Close")] = close
    df.iloc[:, :4] = df.iloc[:, :4].astype(float)
    df["High"] = df[["Open", "High", "Close"]].max(axis=1)
    df["Low"] = df[["Open", "Low", "Close"]].min(axis=1)
    return df


def test_low_close_bounce():
    """Low Close Bounce: QQQ closes in the bottom 10% of its day -> buy at the close,
    sell at the first close above the day before's high (up to 10 days), 5.9% Safety (practice)."""
    import os
    import screener.config as C
    from screener import live, plain
    from screener.bots import teacher
    from screener.skills import load_skills, low_close_bounce as lc
    days = pd.DatetimeIndex(["2026-11-05", "2026-11-06", "2026-11-09"])
    def qqq(h, l, c):
        return pd.DataFrame({"Open": 100.0, "High": [101, 101, h], "Low": [99, 99, l], "Close": [100, 100, c],
                             "Volume": 1e6}, index=days)
    assert lc.signal(qqq(102, 98, 98.3), "2026-11-09")            # closed 7.5% up its range -> yes
    assert not lc.signal(qqq(102, 98, 98.5), "2026-11-09")        # 12.5% up its range -> no
    assert not lc.signal(qqq(100, 100, 100), "2026-11-09")        # no range at all -> no
    assert not lc.signal(qqq(102, 98, 98.3), "2026-11-10")        # today's bar not there yet
    assert lc.SKILL["weather"] == [] and lc.SKILL["name"] in [s["name"] for s in load_skills()]
    assert lc.SKILL["params"]["stop_pct"] == 5.9 and lc.SKILL["params"]["hold_days"] == 10
    # the pick it makes
    now = pd.Timestamp("2026-11-09 17:35", tz=NY)
    pk = lc.make_pick(qqq(102, 98, 98.3), now, "practice")
    assert pk["ticker"] == "QQQ" and pk["order_type"] == "at_close" and pk["mode"] == "practice", pk
    assert pk["entry"] == 98.3 and pk["stop"] == 92.5 and pk["prev_high"] == 102.0, pk
    assert pk["exit_rule"] == "above_prev_high" and pk["hold_days"] == 10 and pk["target"] is None, pk
    # grading day 1: closes 101 (not above 102) -> keep holding; day 2: high was 101.5, closes 101.8 -> sell
    d1 = _day("2026-11-10", high=101.5, close=101.0)
    d2 = _day("2026-11-11", high=102.0, close=101.8)
    r = simulate(pk, d1)
    assert r["status"] == "open" and r["days_held"] == 1, r
    r = simulate(pk, pd.concat([d1, d2]))
    assert r["status"] == "eod" and r["exit_time"] == "15:55" and r["days_held"] == 2 and r["exit_price"] == 101.8, r
    # closes above the day before's high on day 1 -> sold on day 1
    r = simulate(pk, _day("2026-11-10", high=103.0, close=102.5))
    assert r["status"] == "eod" and r["days_held"] == 1 and r["exit_price"] == 102.5, r
    # never closes above: sold at the close of day 10
    flat = pd.concat([_day(d.strftime("%Y-%m-%d"), high=99.0, close=98.8 - 0.01 * k)
                      for k, d in enumerate(pd.bdate_range("2026-11-10", periods=11))])
    r = simulate(pk, flat)
    assert r["status"] == "eod" and r["days_held"] == 10, r
    # opens below the Safety price -> sold at that worse open
    r = simulate(pk, _day("2026-11-10", high=91.5, close=91.0, low=90.5, open_=91.0))
    assert r["status"] == "stop" and r["exit_price"] == 91.0, r
    assert simulate(pk, d1.iloc[:0])["status"] == "open"
    # other picks still sell the old way (no exit_rule = sell on the last hold day)
    old = {**pk, "exit_rule": None, "hold_days": 1}
    assert simulate(old, d1)["status"] == "eod" and simulate({**old, "exit_rule": float("nan"), "hold_days": 2}, d1)["status"] == "open"
    # plain words
    assert plain.nick("IBS Bounce") == "Low Close Bounce (IBS Bounce)"
    text = "\n".join(plain.pick_lines(1, pk))
    assert "at today's closing price" in text and "higher than the day before's high" in text and "next trading day" not in text, text
    line = plain.practice_line(1, pk)
    assert "buy at the close" in line and "higher than the day before's high" in line and "next trading day" not in line, line
    assert teacher.WATCH_OUT.get(lc.SKILL["name"]) and "bottom" in teacher.explain(lc.SKILL)
    # evening job: saves one practice pick and tells Boss; never twice; never while still holding one
    C.PICKS_FILE = "/tmp/dtp_lc_picks.csv"
    if os.path.exists(C.PICKS_FILE):
        os.remove(C.PICKS_FILE)
    sent = []
    msg = lc.evening(now, daily=qqq(102, 98, 98.3), send=sent.append)
    msg2 = lc.evening(now, daily=qqq(102, 98, 98.3), send=sent.append)
    df = live.load_picks()
    assert len(df) == 1 and df.iloc[0]["setup"] == "IBS Bounce" and df.iloc[0]["mode"] == "practice", df
    assert df.iloc[0]["exit_rule"] == "above_prev_high" and df.iloc[0]["prev_high"] == 102.0, df
    assert msg and not msg2 and len(sent) == 1 and "PRACTICE" in sent[0] and "$QQQ" in sent[0], sent
    later = pd.Timestamp("2026-11-10 17:35", tz=NY)                        # next evening, first pick still open
    nxt = pd.DataFrame({"Open": 100.0, "High": [101, 102, 99], "Low": [99, 98, 97], "Close": [100, 98.3, 97.1],
                        "Volume": 1e6}, index=pd.DatetimeIndex(["2026-11-06", "2026-11-09", "2026-11-10"]))
    assert lc.evening(later, daily=nxt, send=sent.append) == "" and len(sent) == 1
    df.loc[0, "status"] = "eod"; live.save_picks(df)                       # once it's sold, a new one may come
    assert lc.evening(later, daily=nxt, send=sent.append) and len(sent) == 2
    os.remove(C.PICKS_FILE)
    print("low close bounce OK")


if __name__ == "__main__":
    test_low_close_bounce()
