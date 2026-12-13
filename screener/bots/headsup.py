"""HEADS-UP BOT - the 9 AM Heads-Up. INFO ONLY: never a pick, never on the scoreboard.

Every weekday at the Bot clock's 9:00 check it compares each watched stock's latest PREMARKET price
(before 9:30) with yesterday's close, and sends Boss the biggest movers up and down, plus SPY and QQQ.
If SPY is 1%+ away, it warns that Market Gap Day may fire at 9:30.

Limits: the free data (Yahoo) shows premarket PRICES but premarket volume as 0, so it can't say how busy
a stock is. And buying big premarket gappers LOST money in our tests - this is a list to look at, not a buy list.
"""
import pandas as pd

NY = "America/New_York"
TOP_N, MIN_PCT, GAP_PCT = 5, 2.0, 1.0


def premarket_price(bars, now):
    """Last price before 9:30 today, or None."""
    if bars is None or not len(bars):
        return None
    now = pd.Timestamp(now).tz_convert(NY)
    idx = bars.index if bars.index.tz is not None else bars.index.tz_localize("UTC")
    idx = idx.tz_convert(NY)
    keep = (idx.normalize() == now.normalize()) & (idx.strftime("%H:%M") < "09:30")
    b = bars[keep]["Close"].dropna()
    return float(b.iloc[-1]) if len(b) else None


def _pct(prev, last):
    return (round((last / prev - 1) * 100, 1) or 0.0) if prev and last else None   # "or 0.0": no "-0.0%"


def movers(prev, last, n=TOP_N, min_pct=MIN_PCT):
    """([(ticker, pct up)...], [(ticker, pct down)...]), biggest first."""
    moves = [(t, _pct(prev.get(t), last.get(t))) for t in last]
    moves = [(t, p) for t, p in moves if p is not None and abs(p) >= min_pct]
    up = sorted([m for m in moves if m[1] > 0], key=lambda m: -m[1])[:n]
    down = sorted([m for m in moves if m[1] < 0], key=lambda m: m[1])[:n]
    return up, down


def _fmt(p):
    return "?" if p is None else f"{p:+.1f}%"


def message(spy, qqq, up, down):
    lines = ["☀️ 9 AM Heads-Up (info only, not picks)", "",
             f"Market before the open: SPY {_fmt(spy)}, QQQ {_fmt(qqq)}"]
    if spy is not None and abs(spy) >= GAP_PCT:
        lines.append(f"⚡ SPY is {abs(spy):.1f}% away from yesterday - Market Gap Day may fire at 9:30.")
    if up:
        lines += ["", "🔼 Up most: " + ", ".join(f"{t} {_fmt(p)}" for t, p in up)]
    if down:
        lines += ["", "🔽 Down most: " + ", ".join(f"{t} {_fmt(p)}" for t, p in down)]
    if not up and not down:
        lines += ["", f"No stock is moving {MIN_PCT:.0f}%+ before the open - a quiet morning."]
    lines += ["", "Premarket prices can change fast by 9:30. Big premarket jumpers lost money when we tested "
                  "buying them - this is just a heads-up. Picks still come at 10:30."]
    return "\n".join(lines)


def run(now, bars=None, prev=None, send=None):
    """9:00 job. Returns the message sent, or "" when there is nothing to send."""
    from ..notify import to_boss
    send = send or to_boss
    now = pd.Timestamp(now).tz_convert(NY)
    if now.weekday() >= 5 or not ("08:55" <= now.strftime("%H:%M") < "09:30"):
        return ""
    if bars is None or prev is None:
        from .. import config as C
        from ..data import _download, get_daily, load_universe
        tickers = list(dict.fromkeys(["SPY", "QQQ"] + load_universe(C.UNIVERSE_FILE)))
        bars = _download(tickers, period="5d", interval="5m", prepost=True)
        today = now.tz_localize(None).normalize()
        prev = {}
        for t, d in get_daily(tickers, period="5d").items():
            d = d[d.index < today]["Close"].dropna()
            if len(d):
                prev[t] = float(d.iloc[-1])
    last = {t: premarket_price(b, now) for t, b in bars.items()}
    if not any(v for v in last.values()):
        return ""                  # no premarket prices yet (holiday or data hiccup): stay quiet
    spy, qqq = _pct(prev.get("SPY"), last.pop("SPY", None)), _pct(prev.get("QQQ"), last.pop("QQQ", None))
    up, down = movers(prev, last)
    msg = message(spy, qqq, up, down)
    send(msg)
    return msg
