"""Low Close Bounce (the "IBS" habit): when QQQ (the Nasdaq-100 fund) ends the day in the bottom 10%
of that day's range, it often bounces soon. Buy at the close, sell at the close of the first day that
ends higher than the day before's high (at most 10 days). Safety price 5.9% below.

Tested on QQQ daily prices 1999-2026 before adding (with the 5.9% Safety): 564 trades, won ~74%,
about +0.61% per trade, held ~4 days; good in both halves (older and newer years). Random days with
the same sell rule made about +0.29%. Losing years: 2001, 2012, 2022. A past test, not a promise.

Like Monday Bounce, it needs today's close, so weather is [] and main.py's evening job calls
evening() after the day's grading. Only one at a time: no new pick while the last one is still held.
"""
import pandas as pd

TICKER = "QQQ"


def find(ctx, p):
    return None                    # never used by the morning scan - see evening()


def ibs(bar):
    """Where the close sits in the day's range: 0 = at the low, 1 = at the high (None if no range)."""
    rng = float(bar["High"]) - float(bar["Low"])
    return (float(bar["Close"]) - float(bar["Low"])) / rng if rng > 0 else None


def signal(daily, today):
    """True when today's QQQ bar is in and it closed in the bottom part of its day range."""
    d = daily.dropna(subset=["High", "Low", "Close"])
    day = pd.Timestamp(today)
    day = (day.tz_localize(None) if day.tzinfo else day).normalize()   # the evening job passes New York time
    if not len(d) or d.index[-1].normalize() != day:
        return False
    x = ibs(d.iloc[-1])
    return x is not None and x < SKILL["params"]["max_ibs"]


def make_pick(daily, now, mode):
    p, bar = SKILL["params"], daily.dropna(subset=["High", "Low", "Close"]).iloc[-1]
    entry = round(float(bar["Close"]), 2)
    stop = round(entry * (1 - p["stop_pct"] / 100), 2)
    return {"date": now.strftime("%Y-%m-%d"), "published_at": now.isoformat(), "mode": mode,
            "ticker": TICKER, "setup": SKILL["name"], "order_type": "at_close", "entry": entry,
            "stop": stop, "target": None, "risk_pct": p["stop_pct"],
            "reason": "QQQ closed near its lowest price of the day - it often bounces within a few days "
                      "(won 74% in a 27-year past test, small wins)",
            "hold_days": p["hold_days"], "exit_rule": "above_prev_high", "prev_high": round(float(bar["High"]), 2)}


def evening(now, daily=None, send=None):
    """Evening job: on signal days, save one pick (graded on the next evenings) and tell Boss. Returns the message."""
    from .. import live, plain
    from ..bots import guard
    from ..data import get_daily
    from ..notify import to_boss
    send = send or to_boss
    if daily is None:
        daily = get_daily([TICKER], period="1mo").get(TICKER)
    if daily is None or not signal(daily, now):
        return ""
    df = live.load_picks()
    if len(df):
        mine = df[df["setup"] == SKILL["name"]]
        if (mine["date"] == now.strftime("%Y-%m-%d")).any():
            return ""              # already saved tonight
        if (mine["status"].isna() | mine["status"].isin(["", "open"])).any():
            return ""              # still holding the last one
    mode = guard.modes().get(SKILL["name"], "practice")
    pick = make_pick(daily, now, mode)
    live.save_picks(pd.concat([df, pd.DataFrame([pick])], ignore_index=True) if len(df) else pd.DataFrame([pick]))
    msg = "\n".join([f"📉 {plain.nick(SKILL['name'])} [{mode.upper()}]", ""] + plain.pick_lines(1, pick)
                    + ["Practice tracking uses today's close. Result comes in a few days."])
    send(msg)
    return msg


SKILL = {
    "name": "IBS Bounce",
    "kid_explainer": "When the whole market (QQQ) ends the day near the bottom of that day's range, it often bounces soon. "
                     "We buy QQQ at the close and sell on the first day it ends higher than the day before's high "
                     "(at most 10 days). Safety price: 5.9% lower. It happens about 20 times a year.",
    "weather": [],                 # not part of the morning scan
    "plays_on": "evenings when QQQ closes near its low of the day",
    "params": {"max_ibs": 0.1, "stop_pct": 5.9, "hold_days": 10},
    "tune": {},
    "find": find,
}
