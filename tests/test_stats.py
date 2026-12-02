# -*- coding: utf-8 -*-
"""统计模块测试：积分榜、近况、交锋、赔率换算。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.stats import (form_string, h2h, implied_probabilities, league_table,
                       team_result)


def _m(home, away, hg, ag, league="E0", date="2026-01-01"):
    return {
        "id": f"{league}-{date}-{home}-{away}", "league": league, "season": "2627",
        "date": date, "time": "20:00", "home": home, "away": away,
        "status": "FINISHED", "fthg": hg, "ftag": ag,
        "ftr": "H" if hg > ag else ("D" if hg == ag else "A"),
    }


def test_team_result_perspective():
    m = _m("A", "B", 2, 1)
    assert team_result(m, "A") == "W"
    assert team_result(m, "B") == "L"
    m = _m("A", "B", 1, 1)
    assert team_result(m, "A") == "D"
    assert team_result(m, "B") == "D"


def test_league_table_points_and_order():
    ms = [
        _m("A", "B", 2, 0),   # A 胜 3 分
        _m("C", "A", 1, 1),   # A 平 1 分、C 平 1 分
        _m("B", "C", 0, 1),   # C 胜 3 分
    ]
    table = league_table(ms, "E0")
    by_team = {r["team"]: r for r in table}
    assert by_team["A"]["pts"] == 4
    assert by_team["C"]["pts"] == 4
    assert by_team["B"]["pts"] == 0
    # A 净胜球 +2 > C 的 +1，同分 A 排前
    assert by_team["A"]["rank"] < by_team["C"]["rank"]


def test_form_string_most_recent_first():
    ms = [
        _m("A", "B", 1, 0, date="2026-01-01"),
        _m("C", "A", 2, 2, date="2026-01-08"),
        _m("A", "D", 0, 1, date="2026-01-15"),
    ]
    form = form_string(ms, "A")
    assert form == ["L", "D", "W"]


def test_h2h_only_between_two_teams():
    ms = [
        _m("A", "B", 1, 0),
        _m("B", "A", 0, 2),
        _m("A", "C", 3, 3),   # 与 C 的比赛不算
    ]
    meet = h2h(ms, "A", "B")
    assert len(meet) == 2


def test_league_table_season_filter():
    """积分榜可以只统计指定赛季。"""
    ms = [
        _m("A", "B", 2, 0, date="2025-01-01"),
        _m("A", "B", 2, 0, date="2026-01-01"),
    ]
    ms[0]["season"] = "2526"
    ms[1]["season"] = "2627"
    cur = {r["team"]: r for r in league_table(ms, "E0", season="2627")}
    assert cur["A"]["p"] == 1 and cur["A"]["pts"] == 3
    all_time = {r["team"]: r for r in league_table(ms, "E0")}
    assert all_time["A"]["p"] == 2 and all_time["A"]["pts"] == 6


def test_implied_probabilities_normalized():
    oi = implied_probabilities({"home": 2.0, "draw": 3.5, "away": 4.0})
    assert oi is not None
    assert abs(sum(oi.values()) - 1.0) < 1e-9
    assert oi["home"] > oi["draw"] > oi["away"]


def test_implied_probabilities_none_on_bad_odds():
    assert implied_probabilities(None) is None
    assert implied_probabilities({"home": 2.0}) is None
