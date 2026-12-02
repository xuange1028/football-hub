# -*- coding: utf-8 -*-
"""Elo 评分模块测试：用合成数据验证评分行为符合直觉。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.elo import compute_elo, expected_home_win


def _m(home, away, hg, ag):
    return {
        "id": f"t-{home}-{away}", "league": "E0", "season": "2627",
        "date": "2026-01-01", "time": "20:00",
        "home": home, "away": away, "status": "FINISHED",
        "fthg": hg, "ftag": ag,
        "ftr": "H" if hg > ag else ("D" if hg == ag else "A"),
    }


def test_win_increases_rating():
    """获胜方 Elo 上升，落败方下降，且零和。"""
    matches = [_m("A", "B", 2, 0)]
    r = compute_elo(matches)
    assert r["A"] > 1500
    assert r["B"] < 1500
    assert abs((r["A"] - 1500) + (r["B"] - 1500)) < 1e-6


def test_draw_moves_ratings_towards_each_other():
    """平局时被看好的一方掉分、弱势一方涨分（预期与现实之差驱动）。"""
    wins = [_m("A", "B", 5, 0)] * 3
    r_after_wins = compute_elo(wins)
    r_after_draw = compute_elo(wins + [_m("A", "B", 1, 1)])
    # 一场平局后：强队 A 掉分，弱队 B 涨分（相比连胜后）
    assert r_after_draw["A"] < r_after_wins["A"]
    assert r_after_draw["B"] > r_after_wins["B"]
    # 但整体仍强于初始状态
    assert r_after_draw["A"] > 1500
    assert r_after_draw["B"] < 1500


def test_expected_home_win_range():
    """期望胜率应在 (0,1) 之间；评分相同且有主场优势时 > 0.5。"""
    p = expected_home_win(1500, 1500)
    assert 0.5 < p < 1.0


def test_big_margin_updates_more():
    """大胜比小胜的评分变化更大。"""
    r1 = compute_elo([_m("A", "B", 1, 0)])
    r2 = compute_elo([_m("A", "B", 4, 0)])
    assert (r2["A"] - 1500) > (r1["A"] - 1500)
