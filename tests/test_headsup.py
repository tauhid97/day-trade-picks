"""Offline checks for the 9 AM Heads-Up: python -m tests.test_headsup"""
import pandas as pd

NY = "America/New_York"


def _pre(day, last, first=None):
    """Premarket 5-minute bars 4:00-9:25 for one day (prices only, volume 0 like the free data)."""
    idx = pd.date_range(f"{day} 04:00", f"{day} 09:25", freq="5min", tz=NY)
    df = pd.DataFrame({"Open": float(first or last), "High": float(last), "Low": float(last),
                       "Close": float(first or last), "Volume": 0.0}, index=idx)
    df.iloc[-1, df.columns.get_loc("Close")] = float(last)
    return df


def test_headsup():
    """9 AM Heads-Up: weekday ~9:00 ET, list the biggest premarket movers. Info only - never a pick."""
    from screener import live
    from screener.bots import headsup as hu
    day, yday = "2026-12-14", "2026-12-11"
    now = pd.Timestamp(f"{day} 09:01", tz=NY)
    # premarket price = last bar before 9:30 today; yesterday's bars and 9:30+ bars are ignored
    bars = pd.concat([_pre(yday, 50.0), _pre(day, 105.0, first=101.0)])
    late = pd.DataFrame({"Open": 999.0, "High": 999.0, "Low": 999.0, "Close": 999.0, "Volume": 1.0},
                        index=pd.DatetimeIndex([pd.Timestamp(f"{day} 09:30", tz=NY)]))
    assert hu.premarket_price(pd.concat([bars, late]), now) == 105.0
    assert hu.premarket_price(_pre(yday, 50.0), now) is None and hu.premarket_price(None, now) is None
    # movers: biggest up and down, sorted, skipping missing prices and tiny moves
    prev = {"AAA": 100.0, "BBB": 100.0, "CCC": 100.0, "DDD": 100.0, "EEE": 100.0, "FFF": 100.0}
    last = {"AAA": 108.0, "BBB": 103.0, "CCC": 96.0, "DDD": 90.0, "EEE": 100.2, "FFF": None}
    up, down = hu.movers(prev, last, n=5, min_pct=1.0)
    assert up == [("AAA", 8.0), ("BBB", 3.0)] and down == [("DDD", -10.0), ("CCC", -4.0)]
    assert hu.movers(prev, last, n=1, min_pct=1.0) == ([("AAA", 8.0)], [("DDD", -10.0)])
    # the message: plain words, info only, and a Gap Day hint when SPY is 1%+ away
    msg = hu.message(1.2, 1.5, up, down)
    for words in ["9 AM Heads-Up", "info only", "SPY +1.2%", "QQQ +1.5%", "AAA +8.0%", "DDD -10.0%",
                  "Market Gap Day may fire at 9:30"]:
        assert words in msg, words
    calm = hu.message(0.3, -0.2, [], [])
    assert "Market Gap Day" not in calm and "No stock is moving 2%+" in calm
    assert "may fire" in hu.message(-1.0, 0.0, [], []) and "may fire" not in hu.message(-0.9, 0.0, [], [])
    assert hu._pct(600.0, 599.99) == 0.0 and "-0.0%" not in hu.message(hu._pct(600.0, 599.99), 0.0, [], [])
    # the job: sends once, weekdays only, between 8:55 and 9:29; never saves a pick
    sent = []
    tick = {"SPY": _pre(day, 606.0), "QQQ": _pre(day, 500.0), "AAA": _pre(day, 110.0), "CCC": _pre(day, 95.0)}
    close = {"SPY": 600.0, "QQQ": 500.0, "AAA": 100.0, "CCC": 100.0}
    before = len(live.load_picks())
    out = hu.run(now, bars=tick, prev=close, send=sent.append)
    assert out and sent == [out] and "AAA +10.0%" in out and "CCC -5.0%" in out and "SPY +1.0%" in out
    assert len(live.load_picks()) == before                       # info only: no pick saved
    assert hu.run(pd.Timestamp("2026-12-12 09:01", tz=NY), bars=tick, prev=close, send=sent.append) == ""
    assert hu.run(pd.Timestamp(f"{day} 09:35", tz=NY), bars=tick, prev=close, send=sent.append) == ""
    assert hu.run(pd.Timestamp(f"{day} 08:30", tz=NY), bars=tick, prev=close, send=sent.append) == ""
    assert hu.run(now, bars={}, prev=close, send=sent.append) == ""  # no premarket prices: stay quiet
    assert len(sent) == 1
    # wired up: main.py job, Bot clock at its 9:00 check (once a day), manual button
    assert "python main.py headsup" in open(".github/workflows/clock.yml").read()
    assert "clock_headsup.txt" in open(".github/workflows/clock.yml").read()
    assert "headsup" in open(".github/workflows/daily.yml").read()
    assert '"headsup"' in open("main.py").read()
    print("test_headsup OK")


if __name__ == "__main__":
    test_headsup()
