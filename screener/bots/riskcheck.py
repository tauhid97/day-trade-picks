"""RISK CHECK BOT - a "What could go wrong" line under each LIVE pick. INFO ONLY: it never changes a trade.

Idea borrowed from TradingAgents' risk agent ("what could make it lose, and what would show it early"),
but with simple free rules instead of paid AI. Up to 2 warnings, most important first:
  earnings report soon, the skill's recent losing run, a falling market (stormy), Safety far away (4%+), social hype.
Plus an early-warning price: halfway from Buy to Safety. In a replay of past picks, trades that touched
that price won only 18% of the time (vs 65% for those that never did) - a sign, not a rule.
"""
import pandas as pd

FINISHED = ("target", "stop", "eod")
LAST_N, MIN_N, FAR_PCT = 8, 3, 4.0


def early_price(p):
    return round(float(p["entry"]) - (float(p["entry"]) - float(p["stop"])) / 2, 2)


def _losing_run(setup, history):
    from .. import plain
    if history is None or not len(history):
        return None
    h = history[(history["setup"] == setup) & history["status"].isin(FINISHED)].sort_values("date")
    r = pd.to_numeric(h["r_multiple"], errors="coerce").dropna().tail(LAST_N)
    if len(r) < MIN_N or r.sum() >= 0:
        return None
    return f"this skill lost {plain.money(r.sum())[1:]} on its last {len(r)} picks"


def warnings(p, weather, history):
    out = []
    if p.get("news") == "earnings":
        out.append("earnings report soon - the price can jump or crash")
    run = _losing_run(p["setup"], history)
    if run:
        out.append(run)
    if weather == "stormy":
        out.append("the whole market is falling today")
    risk = pd.to_numeric(p.get("risk_pct"), errors="coerce")
    if pd.notna(risk) and risk >= FAR_PCT:
        out.append(f"Safety is {risk:.1f}% below the buy - a loss would be a big drop")
    if p.get("hype") == "hype":
        out.append("lots of social-media hype - hyped stocks can reverse fast")
    return out[:2]


def note(p, weather, history):
    w = warnings(p, weather, history)
    head = "⚠️ What could go wrong: " + (" · ".join(w) if w else "nothing special today - just normal risk")
    return (f"{head}\n👀 Early warning: if it falls to ${early_price(p):.2f} after you buy (halfway to Safety), "
            "the idea is weakening.")


def add(live, weather, history):
    for p in live:
        try:
            p["risk_note"] = note(p, weather, history)
        except Exception as e:     # a warning hiccup must never stop the picks
            print("Risk check skipped for", p.get("ticker"), e)
