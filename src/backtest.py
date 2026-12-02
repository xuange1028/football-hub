# -*- coding: utf-8 -*-
"""滚动回测（walk-forward backtest）：用历史数据验证预测模型。

方法：按时间顺序遍历全部比赛。对每一场本赛季（26/27）的比赛：
  1. 只用“该场之前”的历史数据计算 Elo 与攻防指数（严格不偷看未来）；
  2. 预测胜/平/负概率，取概率最大者作为模型选择；
  3. 与真实赛果对比。
统计指标：
  - 命中率：模型选择 == 真实赛果 的比例（基线：永远猜“主队胜”）；
  - RPS（Ranked Probability Score，排位概率分，3 类累计概率版）：
    RPS = 0.5 × Σ[(P1 - R1)² + (P1+P2 - R1-R2)²]，0 为完美，
    “三分天下各 1/3”的随机猜测约为 0.278，越低越好。
"""
from collections import defaultdict

from config import ELO_INIT, LEAGUES
from src.elo import apply_match
from src.loader import sort_key
from src.poisson import (CURRENT_SEASON, league_averages, pick_outcome,
                         predict, team_strengths)

MIN_TEAM_GAMES = 5  # 两队此前合计出场都少于该值时跳过（预测没有依据）


def _games_played(history, team):
    return sum(1 for m in history if m["home"] == team or m["away"] == team)


def run_backtest(matches: list) -> dict:
    """执行滚动回测，返回汇总与逐场明细（用于页面展示“赛前预测 vs 实际”）。"""
    ordered = sorted(matches, key=sort_key)
    ratings = defaultdict(lambda: ELO_INIT)
    history = []
    per_match = []
    stat = defaultdict(lambda: {"n": 0, "hit": 0, "rps": 0.0, "base": 0,
                                "base_rps": 0.0})

    for m in ordered:
        if m["status"] != "FINISHED":
            continue
        if m["season"] == CURRENT_SEASON:
            home_ok = _games_played(history, m["home"]) >= MIN_TEAM_GAMES
            away_ok = _games_played(history, m["away"]) >= MIN_TEAM_GAMES
            if home_ok and away_ok:
                strengths = team_strengths(history, current_season=CURRENT_SEASON)
                avg = league_averages(history)
                pred = predict(m["home"], m["away"], m["league"],
                               ratings, strengths, avg)
                choice = pick_outcome(pred)
                correct = choice == m["ftr"]
                r_h = 1.0 if m["ftr"] == "H" else 0.0
                r_d = 1.0 if m["ftr"] == "D" else 0.0
                r_a = 1.0 if m["ftr"] == "A" else 0.0
                # 标准 RPS（3 类累计概率版）：0 为完美，随机猜测约 0.278
                pc = [pred["win"], pred["win"] + pred["draw"]]
                rc = [r_h, r_h + r_d]
                rps = 0.5 * sum((pc[i] - rc[i]) ** 2 for i in range(2))
                # 基线“永远猜主胜”的 RPS：主胜=0、平=0.5、客胜=1.0
                base_rps = {"H": 0.0, "D": 0.5, "A": 1.0}[m["ftr"]]
                per_match.append({
                    "id": m["id"], "league": m["league"], "date": m["date"],
                    "home": m["home"], "away": m["away"], "ftr": m["ftr"],
                    "choice": choice, "correct": correct,
                    "win": pred["win"], "draw": pred["draw"], "loss": pred["loss"],
                    "most_likely": pred["most_likely"],
                })
                s = stat[m["league"]]
                s["n"] += 1
                s["hit"] += 1 if correct else 0
                s["rps"] += rps
                s["base"] += 1 if m["ftr"] == "H" else 0
                s["base_rps"] += base_rps
        apply_match(ratings, m)
        history.append(m)

    def _summarize(s):
        n = s["n"]
        if not n:
            return None
        return {
            "n": n,
            "accuracy": round(s["hit"] / n, 4),
            "rps": round(s["rps"] / n, 4),
            "baseline_home": round(s["base"] / n, 4),
            "baseline_home_rps": round(s["base_rps"] / n, 4),
        }

    per_league = {code: _summarize(stat[code]) for code in LEAGUES}
    per_league = {k: v for k, v in per_league.items() if v}
    total = {"n": 0, "hit": 0, "rps": 0.0, "base": 0, "base_rps": 0.0}
    for s in stat.values():
        total["n"] += s["n"]
        total["hit"] += s["hit"]
        total["rps"] += s["rps"]
        total["base"] += s["base"]
        total["base_rps"] += s["base_rps"]

    return {
        "overall": _summarize(total),
        "per_league": per_league,
        "matches": per_match,
    }
