"""Retired skills stay off the team: python -m tests.test_retired"""


def test_retired():
    """Boss retired New Monthly High (20-Day Breakout) on 2026-11-29: its file is kept as _breakout_20d.py
    (files starting with _ are skipped), so it makes no new picks. Old picks keep their nickname."""
    from screener import plain
    from screener.skills import load_skills
    names = [s["name"] for s in load_skills()]
    assert "20-Day Breakout" not in names, names
    assert len(names) == 19, names               # 17 after retiring, + Market Gap Day (2026-12-06), + Crash Day Bargain
    assert plain.nick("20-Day Breakout") == "New Monthly High (20-Day Breakout)"
    print("retired OK")


if __name__ == "__main__":
    test_retired()
