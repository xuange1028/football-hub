# -*- coding: utf-8 -*-
"""泊松预测模型测试：用合成数据验证概率性质。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.poisson import (league_averages, pick_outcome, predict,
                         team_strengths)


def _m(home, away, hg, ag, season="2627"):
    return {
        "id": f"{home}-{away}", "league": "E0", "season": season,
        "date": "2026-01-01", "time": "20:00",
        "home": home, "away": away, "status": "FINISHED",
        "fthg": hg, "ftag": ag,
        "ftr": "H" if hg > ag else ("D" if hg == ag else "A"),
        "stats": {},
    }


def _build_matches():
    """A 是强队（主场 3-0 胜 B、客场 2-0 胜 C），B/C 为弱队。"""
    ms = []
    for _ in range(10):
        ms.append(_m("A", "B", 3, 0))
        ms.append(_m("C", "A", 0, 2))
    return ms


def test_win_draw_loss_sum_to_one():
    ms = _build_matches()
    ratings = {"A": 1600, "B": 1400}
    strengths = team_strengths(ms)
    avg = league_averages(ms)
    pred = predict("A", "B", "E0", ratings, strengths, avg, with_matrix=True)
    # 概率字段保留 4 位小数，因此和与 1 的误差允许到 1e-3 量级
    assert abs(pred["win"] + pred["draw"] + pred["loss"] - 1.0) < 5e-4


def test_strong_home_team_is_favorite():
    ms = _build_matches()
    ratings = {"A": 1600, "B": 1400}
    strengths = team_strengths(ms)
    avg = league_averages(ms)
    pred = predict("A", "B", "E0", ratings, strengths, avg)
    assert pred["win"] > pred["loss"]
    assert pick_outcome(pred) == "H"


def test_matrix_argmax_is_most_likely():
    ms = _build_matches()
    ratings = {"A": 1600, "B": 1400}
    strengths = team_strengths(ms)
    avg = league_averages(ms)
    pred = predict("A", "B", "E0", ratings, strengths, avg, with_matrix=True)
    i, j = map(int, pred["most_likely"].split("-"))
    best = max(max(row) for row in pred["matrix"])
    assert abs(pred["matrix"][i][j] - best) < 1e-9


def test_strengths_fall_back_for_new_team():
    """没有历史数据的球队攻防指数回退为 1.0（联赛平均水平）。"""
    ms = _build_matches()
    strengths = team_strengths(ms)
    assert strengths["A"]["att_h"] > 1.0   # 强队进攻指数高于平均
    # 未知球队（无任何比赛）不应出现在结果里，predict 时走默认 1.0
    pred = predict("NEW1", "NEW2", "E0", {"NEW1": 1500, "NEW2": 1500},
                   strengths, league_averages(ms))
    assert 0 < pred["lam_h"] < 6
    assert 0 < pred["lam_a"] < 6


def test_league_averages():
    ms = [_m("A", "B", 2, 0), _m("B", "A", 1, 1)]
    avg = league_averages(ms)
    mu_h, mu_a = avg["E0"]
    assert abs(mu_h - 1.5) < 1e-9   # 主队进球 (2+1)/2
    assert abs(mu_a - 0.5) < 1e-9   # 客队进球 (0+1)/2
