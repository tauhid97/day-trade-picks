"""Market Gap Day: on mornings when the whole market (SPY) OPENS 1% or more away from yesterday's
close - up or down - buy QQQ (the Nasdaq-100 fund) right at the 9:30 open and sell at 3:55 PM the
same day. Safety price 5% below. A day trade: never held overnight.

Tested on daily prices 1999-2026 before adding: 659 gap days (about 23 a year), won 55%, about
+0.23% per trade after costs (older years +0.30%, newer +0.16%, 2021+ +0.12%); buying QQQ at the
open on ordinary days lost about -0.04%. With the 5% Safety: about +0.19%. 7 losing years of 26.
Timing matters: in a 2-year hourly check, buying at 10:30 instead of 9:30 LOST money. So the
morning run waits for 9:30 and skips the day if it is late (after 9:45). A past test, not a promise.

Not part of the 10:30 scan (weather is []): the Bot clock (clock.yml) runs main.py's "gapday"
job at its 9:30 check, which waits for 9:31 and calls morning().
"""
import pandas as pd

TICKER, MARKET = "QQQ", "SPY"
NY = "America/New_York"


def find(ctx, p):
    return None                    # never used by the 10:30 scan - see morning()


def gap(prev_close, open_):
    """How far the market opened from yesterday's close, e.g. 0.012 = up 1.2%."""
    return round(float(open_) / float(prev_close) - 1, 4)


def signal(prev_close, open_):
    if prev_close is None or open_ is None or not prev_close:
        return False
    return abs(gap(prev_close, open_)) * 100 >= SKILL["params"]["min_gap_pct"]


def make_pick(qqq_open, g, now, mode):
    p = SKILL["params"]
    entry = round(float(qqq_open), 2)
    stop = round(entry * (1 - p["stop_pct"] / 100), 2)
    opened = pd.Timestamp(now).tz_convert(NY).normalize() + pd.Timedelta(hours=9, minutes=30)
    way = "UP" if g > 0 else "DOWN"
    return {"date": opened.strftime("%Y-%m-%d"), "published_at": opened.isoformat(), "mode": mode,
            "ticker": TICKER, "setup": SKILL["name"], "order_type": "at_open", "entry": entry,
            "stop": stop, "target": None, "risk_pct": p["stop_pct"],
            "reason": f"The whole market (SPY) opened {way} {abs(g) * 100:.1f}% from yesterday - on big gap days "
                      "QQQ often keeps moving up during the day (won 55% in a 27-year past test, small wins)",
            "hold_days": p["hold_days"]}


def _today(bars, now):
    if bars is None or not len(bars):
        return None
    b = bars[bars.index.normalize() == pd.Timestamp(now).tz_convert(NY).normalize()]
    return b if len(b) and b.index[0].strftime("%H:%M") == "09:30" else None


def morning(now, spy=None, qqq=None, prev_close=None, send=None):
    """9:31 job. Returns the message sent, "" when there is nothing to do today,
    or None when today's 9:30 prices aren't in yet (try again in a minute)."""
    from .. import live, plain
    from ..bots import guard
    from ..data import get_daily, get_intraday
    from ..notify import to_boss
    send = send or to_boss
    now = pd.Timestamp(now).tz_convert(NY)
    if now.weekday() >= 5 or now.strftime("%H:%M") > SKILL["params"]["latest"]:
        return ""                  # weekend, or too late to buy near the open
    if spy is None or qqq is None:
        bars = get_intraday([MARKET, TICKER], period="5d", interval="5m")
        spy, qqq = bars.get(MARKET), bars.get(TICKER)
    spy_t, qqq_t = _today(spy, now), _today(qqq, now)
    if spy_t is None or qqq_t is None:
        return None
    if prev_close is None:
        d = get_daily([MARKET], period="1mo").get(MARKET)
        d = d[d.index < now.tz_localize(None).normalize()] if d is not None else None
        prev_close = float(d["Close"].dropna().iloc[-1]) if d is not None and len(d) else None
    spy_open = float(spy_t["Open"].iloc[0])
    if not signal(prev_close, spy_open):
        return ""
    df = live.load_picks()
    day = now.strftime("%Y-%m-%d")
    if len(df) and ((df["date"] == day) & (df["setup"] == SKILL["name"])).any():
        return ""                  # already sent this morning
    mode = guard.modes().get(SKILL["name"], "practice")
    pick = make_pick(qqq_t["Open"].iloc[0], gap(prev_close, spy_open), now, mode)
    live.save_picks(pd.concat([df, pd.DataFrame([pick])], ignore_index=True) if len(df) else pd.DataFrame([pick]))
    msg = "\n".join([f"📊 {plain.nick(SKILL['name'])} [{mode.upper()}]", ""] + plain.pick_lines(1, pick)
                    + ["Practice tracking uses the 9:30 opening price. Result comes this evening."])
    send(msg)
    return msg


SKILL = {
    "name": "Gap Day QQQ",
    "kid_explainer": "On mornings when the whole market opens with a big jump or drop (1% or more from yesterday), "
                     "QQQ often keeps climbing during the day. We buy QQQ right at the 9:30 open and sell at 3:55 PM. "
                     "Safety price: 5% lower. It happens about 2 times a month.",
    "weather": [],                 # not part of the 10:30 scan
    "plays_on": "mornings when SPY opens 1% or more away from yesterday's close",
    "params": {"min_gap_pct": 1.0, "stop_pct": 5.0, "hold_days": 1, "latest": "09:45"},
    "tune": {},
    "find": find,
}
