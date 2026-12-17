"""Crash Day Bargain: on mornings when the whole market (SPY) OPENS 1% or more DOWN from yesterday's close,
buy the ONE watched stock that opened down the most (at least 4%) right at the 9:30 open, and sell at
3:55 PM the same day. Safety price 10% below. A day trade: never held overnight.

Tested on 2 years of hourly prices (2024-2026, the bot's ~180 stocks) before adding: 33 crash mornings,
won 55%, about +2.7% per trade with the 10% Safety (+3.3% average, +2.2% typical day, without it).
Buying QQQ on the same mornings made only about +0.35%. WARNINGS: very wild (best +26.6%, worst about -8%),
only 1-2 times a month, a small test (33 days), and today's stock list leaves out companies that
crashed and disappeared, so the test may look better than reality. A past test, not a promise.

Not part of the 10:30 scan (weather is []): main.py's "gapday" job (Bot clock, 9:30) calls morning().
"""
import pandas as pd

MARKET = "SPY"
SKIP = {"SPY", "QQQ"}
NY = "America/New_York"


def find(ctx, p):
    return None                    # never used by the 10:30 scan - see morning()


def _gap(prev, open_):
    return round(float(open_) / float(prev) - 1, 4)


def crash(prev_close, open_):
    """True when SPY opened 1%+ DOWN."""
    if not prev_close or open_ is None:
        return False
    return _gap(prev_close, open_) * 100 <= -SKILL["params"]["min_spy_gap_pct"]


def choose(opens, prev):
    """(ticker, gap) of the stock that opened down the most (4%+), or None."""
    best = None
    for t, o in opens.items():
        if t in SKIP or o is None or not prev.get(t):
            continue
        g = _gap(prev[t], o)
        if g * 100 <= -SKILL["params"]["min_stock_gap_pct"] and (best is None or g < best[1]):
            best = (t, g)
    return best


def make_pick(ticker, open_, gap, spy_gap, now, mode):
    p = SKILL["params"]
    entry = round(float(open_), 2)
    opened = pd.Timestamp(now).tz_convert(NY).normalize() + pd.Timedelta(hours=9, minutes=30)
    return {"date": opened.strftime("%Y-%m-%d"), "published_at": opened.isoformat(), "mode": mode,
            "ticker": ticker, "setup": SKILL["name"], "order_type": "at_open", "entry": entry,
            "stop": round(entry * (1 - p["stop_pct"] / 100), 2), "target": None, "risk_pct": p["stop_pct"],
            "reason": f"The whole market (SPY) opened DOWN {abs(spy_gap) * 100:.1f}% and {ticker} opened DOWN "
                      f"{abs(gap) * 100:.1f}% - the biggest drop on our list. On crash mornings the hardest-hit stock "
                      "often bounces during the day (won 55% in a 2-year test, with big swings both ways)",
            "hold_days": p["hold_days"]}


def _open_today(b, now):
    if b is None or not len(b):
        return None
    b = b[b.index.normalize() == now.normalize()]
    return float(b["Open"].iloc[0]) if len(b) and b.index[0].strftime("%H:%M") == "09:30" else None


def morning(now, bars=None, prev=None, send=None):
    """9:31 job. Returns the message sent, "" when there is nothing to do today,
    or None when SPY's 9:30 price isn't in yet (try again in a minute)."""
    from .. import config as C
    from .. import live, plain
    from ..bots import guard
    from ..data import get_daily, get_intraday, load_universe
    from ..notify import to_boss
    send = send or to_boss
    now = pd.Timestamp(now).tz_convert(NY)
    if now.weekday() >= 5 or now.strftime("%H:%M") > SKILL["params"]["latest"]:
        return ""                  # weekend, or too late to buy near the open
    if bars is None or prev is None:
        tickers = list(dict.fromkeys([MARKET] + load_universe(C.UNIVERSE_FILE)))
        bars = get_intraday(tickers, period="5d", interval="5m")
        today = now.tz_localize(None).normalize()
        prev = {}
        for t, d in get_daily(tickers, period="1mo").items():
            d = d[d.index < today]["Close"].dropna()
            if len(d):
                prev[t] = float(d.iloc[-1])
    spy_open = _open_today(bars.get(MARKET), now)
    if spy_open is None:
        return None
    if not crash(prev.get(MARKET), spy_open):
        return ""
    df = live.load_picks()
    day = now.strftime("%Y-%m-%d")
    if len(df) and ((df["date"] == day) & (df["setup"] == SKILL["name"])).any():
        return ""                  # already sent this morning
    best = choose({t: _open_today(b, now) for t, b in bars.items()}, prev)
    if best is None:
        return ""
    t, g = best
    mode = guard.modes().get(SKILL["name"], "practice")
    pick = make_pick(t, _open_today(bars[t], now), g, _gap(prev[MARKET], spy_open), now, mode)
    live.save_picks(pd.concat([df, pd.DataFrame([pick])], ignore_index=True) if len(df) else pd.DataFrame([pick]))
    msg = "\n".join([f"💥 {plain.nick(SKILL['name'])} [{mode.upper()}]", ""] + plain.pick_lines(1, pick)
                    + ["Practice tracking uses the 9:30 opening price. Result comes this evening."])
    send(msg)
    return msg


SKILL = {
    "name": "Crash Day Bargain",
    "kid_explainer": "On mornings when the whole market opens 1% or more DOWN, we buy the one stock on our list "
                     "that fell the most (4% or more) right at the 9:30 open and sell at 3:55 PM. The hardest-hit "
                     "stock often bounces back a bit during the day. Safety price: 10% lower. About 1-2 times a month.",
    "weather": [],                 # not part of the 10:30 scan
    "plays_on": "mornings when SPY opens 1% or more DOWN from yesterday's close",
    "params": {"min_spy_gap_pct": 1.0, "min_stock_gap_pct": 4.0, "stop_pct": 10.0, "hold_days": 1, "latest": "09:45"},
    "tune": {},
    "find": find,
}
