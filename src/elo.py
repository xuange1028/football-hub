# -*- coding: utf-8 -*-
"""Elo 评分系统（实力模型之一）。

原理（面向答辩可讲的要点）：
- 每支球队初始 1500 分，五大联赛共用一套评分空间；
- 赛前计算主队期望胜率：
      we = 1 / (1 + 10^(-(elo主 + 主场优势 - elo客) / 400))
- 赛后按实际结果 S（胜=1、平=0.5、负=0）更新：
      elo' = elo + K * G * (S - we)
  G 为净胜球放大系数：净胜球越大，说明实力差越明显，评分调整越快；
- 主队加多少、客队减多少（零和），保证评分系统稳定不漂移。
"""
from collections import defaultdict

from config import ELO_INIT, ELO_HOME_ADV, ELO_K


def expected_home_win(elo_home: float, elo_away: float) -> float:
    """主队期望胜率（含主场优势加成）。"""
    return 1.0 / (1.0 + 10 ** (-((elo_home + ELO_HOME_ADV) - elo_away) / 400.0))


def _goal_multiplier(goal_diff: int) -> float:
    """净胜球放大系数：赢 1 球=1.0，2 球=1.5，3 球以上按 (11+gd)/8 递增。"""
    if goal_diff <= 1:
        return 1.0
    if goal_diff == 2:
        return 1.5
    return (11.0 + goal_diff) / 8.0


def apply_match(ratings: dict, m: dict) -> None:
    """把一场比赛的结果应用到 Elo 评分上（原地更新两队评分）。"""
    r_h, r_a = ratings[m["home"]], ratings[m["away"]]
    we = expected_home_win(r_h, r_a)
    if m["ftr"] == "H":
        s, g = 1.0, _goal_multiplier(m["fthg"] - m["ftag"])
    elif m["ftr"] == "D":
        s, g = 0.5, 1.0
    else:
        s, g = 0.0, _goal_multiplier(m["ftag"] - m["fthg"])
    delta = ELO_K * g * (s - we)
    ratings[m["home"]] = r_h + delta
    ratings[m["away"]] = r_a - delta


def compute_elo(matches: list) -> dict:
    """按时间顺序遍历全部已完赛比赛，返回 {队名: 当前 Elo 分}。

    matches 需已按时间排序（loader 保证）。
    """
    ratings = defaultdict(lambda: ELO_INIT)
    for m in matches:
        if m["status"] == "FINISHED":
            apply_match(ratings, m)
    return dict(ratings)


def elo_ranking(ratings: dict) -> list:
    """Elo 从高到低排序，返回 [(名次, 队名, Elo分), ...]。"""
    ordered = sorted(ratings.items(), key=lambda kv: -kv[1])
    return [(i + 1, team, round(elo, 1)) for i, (team, elo) in enumerate(ordered)]
