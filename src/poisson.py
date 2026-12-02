# -*- coding: utf-8 -*-
"""泊松比分预测模型（核心预测模型）。

整体思路（Dixon-Coles 模型的简化实现，答辩重点）：
1. 攻防指数：某队“主场场均进球 ÷ 联赛主场平均进球”＝主场进攻指数，
   “客场场均失球 ÷ 联赛主场平均进球”＝客场防守指数，其余对称。
2. 预期进球：
       λ主 = 联赛主场平均进球 × 主队攻 × 客队防
       λ客 = 联赛客场平均进球 × 客队攻 × 主队防
3. Elo 修正：用 Elo 期望胜率对 λ 做小幅指数修正（胜率越偏离 50%，修正越大）。
4. 泊松分布：P(X=k) = λ^k · e^-λ / k!。假设双方进球相互独立，
   比分概率 P(i:j) = P主(i) × P客(j)。
5. Dixon-Coles 低比分修正：真实足球中 0-0/1-0/0-1/1-1 与“独立泊松”有系统性
   偏差，用经验系数 ρ 修正这四个格子后整体归一化。
6. 输出胜/平/负概率、最可能比分、比分概率矩阵、大小球概率。
"""
import math
from collections import defaultdict

from config import DC_RHO, ELO_BLEND, ELO_INIT, MAX_GOALS
from src.elo import expected_home_win

CURRENT_SEASON = "2627"   # 攻防指数优先取本赛季样本
MIN_SIDE_GAMES = 4        # 主/客样本不足该场数时并入历史样本
SHRINK = 0.6              # 攻防指数向联赛平均（1.0）收缩的比例


# ---------------------------------------------------------------------------
# 攻防指数
# ---------------------------------------------------------------------------
def league_averages(matches: list) -> dict:
    """每联赛的场均进球：{league: (主场场均, 客场场均)}。"""
    sums = defaultdict(lambda: [0, 0, 0])
    for m in matches:
        if m["status"] != "FINISHED":
            continue
        s = sums[m["league"]]
        s[0] += m["fthg"]
        s[1] += m["ftag"]
        s[2] += 1
    return {lg: (s[0] / s[2], s[1] / s[2]) for lg, s in sums.items() if s[2] > 0}


def _empty_box():
    return {"hg": 0, "hc": 0, "ag": 0, "ac": 0, "hn": 0, "an": 0}


def team_strengths(matches: list, current_season=CURRENT_SEASON) -> dict:
    """计算每队攻防指数。

    返回 {队名: {"att_h", "def_h", "att_a", "def_a", "hgames", "agames"}}。
    指数为 1.0 表示与联赛平均水平持平；>1 表示攻强/防弱。
    本赛季单边样本 < MIN_SIDE_GAMES 场时，自动并入历史赛季样本。
    """
    avg = league_averages(matches)
    boxes = defaultdict(lambda: {"cur": _empty_box(), "hist": _empty_box()})

    for m in matches:
        if m["status"] != "FINISHED":
            continue
        h, a = m["home"], m["away"]
        box = boxes[h]["cur" if m.get("season") == current_season else "hist"]
        box["hg"] += m["fthg"]; box["hc"] += m["ftag"]; box["hn"] += 1
        box = boxes[a]["cur" if m.get("season") == current_season else "hist"]
        box["ag"] += m["ftag"]; box["ac"] += m["fthg"]; box["an"] += 1

    strengths = {}
    for team, b in boxes.items():
        mu_h, mu_a = avg.get(_league_of(matches, team), (1.4, 1.1))
        mu_h = mu_h if mu_h else 1.4   # 防御：样本极端时场均进球可能为 0
        mu_a = mu_a if mu_a else 1.1
        # 主/客样本不足 MIN_SIDE_GAMES 场时并入历史样本（进攻与防守同规则）
        if b["cur"]["hn"] >= MIN_SIDE_GAMES:
            h_avg, hc_avg, h_n = (b["cur"]["hg"] / b["cur"]["hn"],
                                  b["cur"]["hc"] / b["cur"]["hn"], b["cur"]["hn"])
        else:
            h_n = b["cur"]["hn"] + b["hist"]["hn"]
            h_avg = (b["cur"]["hg"] + b["hist"]["hg"]) / h_n if h_n else 0.0
            hc_avg = (b["cur"]["hc"] + b["hist"]["hc"]) / h_n if h_n else 0.0
        if b["cur"]["an"] >= MIN_SIDE_GAMES:
            a_avg, ac_avg, a_n = (b["cur"]["ag"] / b["cur"]["an"],
                                  b["cur"]["ac"] / b["cur"]["an"], b["cur"]["an"])
        else:
            a_n = b["cur"]["an"] + b["hist"]["an"]
            a_avg = (b["cur"]["ag"] + b["hist"]["ag"]) / a_n if a_n else 0.0
            ac_avg = (b["cur"]["ac"] + b["hist"]["ac"]) / a_n if a_n else 0.0

        # 收缩估计：把指数向 1.0（联赛平均水平）拉回一部分。
        # 本赛季样本只有十几场，极端指数（如 2.5 倍进攻）不可靠，
        # 收缩可以避免对近期状态过度自信、提高概率校准质量（回测验证）。
        def shrink(x):
            return 1.0 + (x - 1.0) * SHRINK

        strengths[team] = {
            "att_h": shrink((h_avg / mu_h) if h_n else 1.0),
            "def_h": shrink((hc_avg / mu_a) if h_n else 1.0),
            "att_a": shrink((a_avg / mu_a) if a_n else 1.0),
            "def_a": shrink((ac_avg / mu_h) if a_n else 1.0),
            "hgames": h_n,
            "agames": a_n,
        }
    return strengths


def _league_of(matches, team):
    """球队所在联赛（取最近一次出场）。"""
    for m in reversed(matches):
        if m["home"] == team or m["away"] == team:
            return m["league"]
    return None


# ---------------------------------------------------------------------------
# 泊松概率与预测
# ---------------------------------------------------------------------------
def _poisson_pmf(k: int, lam: float) -> float:
    return math.exp(-lam) * lam ** k / math.factorial(k)


def _dc_tau(i: int, j: int, lam_h: float, lam_a: float, rho: float) -> float:
    """Dixon-Coles 低比分修正系数（仅作用于 0-0/1-0/0-1/1-1 四个格子）。"""
    if i == 0 and j == 0:
        return 1.0 - lam_h * lam_a * rho
    if i == 1 and j == 0:
        return 1.0 + lam_h * rho
    if i == 0 and j == 1:
        return 1.0 + lam_a * rho
    if i == 1 and j == 1:
        return 1.0 - rho
    return 1.0


def predict(home: str, away: str, league: str, ratings: dict, strengths: dict,
            avg: dict, with_matrix: bool = False) -> dict:
    """预测一场比赛：返回胜平负概率、最可能比分等。

    参数：
        avg       league_averages() 的结果
        with_matrix  是否附带完整比分概率矩阵（详情页用，批量预测时省内存）
    """
    mu_h, mu_a = avg.get(league, (1.4, 1.1))
    mu_h = mu_h if mu_h else 1.4
    mu_a = mu_a if mu_a else 1.1
    sh = strengths.get(home, {"att_h": 1, "def_h": 1, "att_a": 1, "def_a": 1})
    sa = strengths.get(away, {"att_h": 1, "def_h": 1, "att_a": 1, "def_a": 1})

    # 1) 攻防指数给出基础预期进球
    lam_h = mu_h * sh["att_h"] * sa["def_a"]
    lam_a = mu_a * sa["att_a"] * sh["def_h"]

    # 2) Elo 修正：期望胜率偏离 50% 越大，对 λ 的修正越大
    we = expected_home_win(ratings.get(home, ELO_INIT), ratings.get(away, ELO_INIT))
    lam_h *= math.exp(2.0 * ELO_BLEND * (we - 0.5))
    lam_a *= math.exp(2.0 * ELO_BLEND * (0.5 - we))

    # 3) 防极端值
    lam_h = max(0.2, min(5.0, lam_h))
    lam_a = max(0.2, min(5.0, lam_a))

    # 4) 比分概率矩阵（独立泊松 + Dixon-Coles 修正 + 归一化）
    n = MAX_GOALS + 1
    matrix = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            p = _poisson_pmf(i, lam_h) * _poisson_pmf(j, lam_a)
            p *= _dc_tau(i, j, lam_h, lam_a, DC_RHO)  # 仅低比分四格生效
            matrix[i][j] = p
    total = sum(sum(row) for row in matrix)
    for i in range(n):
        for j in range(n):
            matrix[i][j] /= total

    win = sum(matrix[i][j] for i in range(n) for j in range(i))
    draw = sum(matrix[i][i] for i in range(n))
    loss = sum(matrix[i][j] for i in range(n) for j in range(i + 1, n))
    over25 = sum(matrix[i][j] for i in range(n) for j in range(n) if i + j > 2)

    flat = [((i, j), matrix[i][j]) for i in range(n) for j in range(n)]
    flat.sort(key=lambda kv: -kv[1])
    top_scores = [[f"{i}-{j}", round(p, 4)] for (i, j), p in flat[:5]]
    best_i, best_j = flat[0][0]

    exp_h = sum(i * sum(matrix[i][j] for j in range(n)) for i in range(n))
    exp_a = sum(j * sum(matrix[i][j] for i in range(n)) for j in range(n))

    result = {
        "lam_h": round(lam_h, 2),
        "lam_a": round(lam_a, 2),
        "win": round(win, 4),
        "draw": round(draw, 4),
        "loss": round(loss, 4),
        "exp_goals_home": round(exp_h, 2),
        "exp_goals_away": round(exp_a, 2),
        "most_likely": f"{best_i}-{best_j}",
        "most_likely_prob": round(flat[0][1], 4),
        "top_scores": top_scores,
        "over25": round(over25, 4),
        "under25": round(1.0 - over25, 4),
    }
    if with_matrix:
        result["matrix"] = [[round(v, 4) for v in row] for row in matrix]
    return result


def pick_outcome(pred: dict) -> str:
    """返回模型判定：'H'/'D'/'A'（概率最大者）。"""
    best = max(("H", pred["win"]), ("D", pred["draw"]), ("A", pred["loss"]), key=lambda kv: kv[1])
    return best[0]
