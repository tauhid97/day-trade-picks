"""Offline checks for the "What could go wrong" lines: python -m tests.test_riskcheck"""
import pandas as pd


def _pick(**kw):
    p = {"ticker": "AAA", "setup": "Bull Flag", "order_type": "buy_stop", "entry": 100.0, "stop": 98.0,
         "target": 104.0, "risk_pct": 2.0, "reason": "test", "news": "news", "hype": "quiet"}
    p.update(kw)
    return p


def _history(setup, rs):
    return pd.DataFrame({"date": [f"2026-11-{i + 1:02d}" for i in range(len(rs))], "setup": setup,
                         "status": "stop", "r_multiple": rs})


def test_riskcheck():
    """Info only: up to 2 warnings + an early-warning price (halfway to Safety). Never changes a trade."""
    from screener import plain
    from screener.bots import riskcheck as rc
    empty = _history("Bull Flag", [])
    # early warning = halfway between Buy and Safety
    assert rc.early_price(_pick()) == 99.0 and rc.early_price(_pick(entry=50.0, stop=46.5)) == 48.25
    # calm pick: no warnings, plain "normal risk"
    w = rc.warnings(_pick(), "sunny", empty)
    assert w == []
    note = rc.note(_pick(), "sunny", empty)
    assert "nothing special today" in note and "$99.00" in note and "halfway to Safety" in note
    # each rule on its own
    assert any("earnings" in x for x in rc.warnings(_pick(news="earnings"), "sunny", empty))
    assert any("market is falling" in x for x in rc.warnings(_pick(), "stormy", empty))
    assert any("5.0% below" in x for x in rc.warnings(_pick(stop=95.0, risk_pct=5.0), "sunny", empty))
    assert any("hype" in x for x in rc.warnings(_pick(hype="hype"), "sunny", empty))
    losing = _history("Bull Flag", [-1.0, 0.5, -0.4, 0.0])            # -0.9R = -$9.00 on 4 picks
    assert any("lost $9.00 on its last 4 picks" in x for x in rc.warnings(_pick(), "sunny", losing))
    assert rc.warnings(_pick(), "sunny", _history("Bull Flag", [-1.0, -1.0])) == []      # under 3 picks: too few
    assert rc.warnings(_pick(), "sunny", _history("Bull Flag", [1.0, -0.5, 0.2])) == []  # winning run: fine
    assert rc.warnings(_pick(), "sunny", _history("Other", [-1.0, -1.0, -1.0])) == []    # other skill's run
    eight = _history("Bull Flag", [-1.0] * 5 + [1.0] * 8)            # only the last 8 count: +$30.00 -> fine
    assert rc.warnings(_pick(), "sunny", eight) == []
    unfinished = _history("Bull Flag", [-1.0, -1.0, -1.0]).assign(status="open")
    assert rc.warnings(_pick(), "sunny", unfinished) == []
    # at most 2, most important first (earnings, losing run, stormy market, far Safety, hype)
    many = rc.warnings(_pick(news="earnings", hype="hype", stop=95.0, risk_pct=5.0), "stormy", losing)
    assert len(many) == 2 and "earnings" in many[0] and "lost $9.00" in many[1]
    assert rc.note(_pick(news="earnings"), "stormy", empty).count(" · ") == 1
    # added to LIVE picks only, shown in the pick message, never saved or posted to the community
    live, practice = [_pick()], [_pick(ticker="BBB")]
    rc.add(live, "sunny", empty)
    assert "risk_note" in live[0] and "risk_note" not in practice[0]
    assert live[0]["risk_note"] in plain.pick_lines(1, live[0])
    assert (live[0]["entry"], live[0]["stop"], live[0]["target"]) == (100.0, 98.0, 104.0)  # trade unchanged
    rc.add([_pick(entry=None)], "sunny", empty)                          # odd pick: skipped, no crash
    src = open("screener/live.py").read()
    assert "riskcheck.add(live" in src and src.count('"risk_note"') >= 2
    print("riskcheck OK")


if __name__ == "__main__":
    test_riskcheck()
