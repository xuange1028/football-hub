# -*- coding: utf-8 -*-
"""统计模块：近况、交锋记录、积分榜、球队赛季数据、赔率隐含概率。"""
from collections import defaultdict

from src.loader import sort_key


def recent_matches(matches: list, team: str, n: int = 5, before: str = None) -> list:
    """球队最近 n 场已完赛比赛（时间倒序）。

    before: 可选日期字符串 "2026-11-29"，只统计该日期之前的比赛（避免“偷看未来”）。
    """
    mine = [m for m in matches
            if m["status"] == "FINISHED"
            and (m["home"] == team or m["away"] == team)
            and (before is None or m["date"] < before)]
    mine.sort(key=sort_key, reverse=True)
    return mine[:n]


def team_result(m: dict, team: str) -> str:
    """从某队视角看一场比赛的结果：'W'/'D'/'L'。"""
    if m["home"] == team:
        return {"H": "W", "D": "D", "A": "L"}[m["ftr"]]
    return {"H": "L", "D": "D", "A": "W"}[m["ftr"]]


def form_string(matches: list, team: str, n: int = 5, before: str = None) -> list:
    """球队近 n 场战绩字符串列表，如 ['W','W','D','L','W']。"""
    return [team_result(m, team) for m in recent_matches(matches, team, n, before)]


def h2h(matches: list, t1: str, t2: str, limit: int = 10) -> list:
    """两队历史交锋（时间倒序，最多 limit 场）。"""
    meet = [m for m in matches
            if m["status"] == "FINISHED" and {m["home"], m["away"]} == {t1, t2}]
    meet.sort(key=sort_key, reverse=True)
    return meet[:limit]


def league_table(matches: list, league: str, season: str = None) -> list:
    """积分榜（胜3平1，同分依次比净胜球、进球数）。

    season 给定（如 "2627"）时只统计该赛季的比赛；None 则统计全部。
    返回 [{"team","p","w","d","l","gf","ga","gd","pts","rank"}, ...]，已排序。
    """
    rows = defaultdict(lambda: {"team": None, "p": 0, "w": 0, "d": 0, "l": 0,
                                "gf": 0, "ga": 0, "pts": 0})
    for m in matches:
        if m["league"] != league or m["status"] != "FINISHED":
            continue
        if season and m.get("season") != season:
            continue
        for team, gf, ga, res in (
            (m["home"], m["fthg"], m["ftag"], m["ftr"]),
            (m["away"], m["ftag"], m["fthg"], {"H": "A", "D": "D", "A": "H"}[m["ftr"]]),
        ):
            r = rows[team]
            r["team"] = team
            r["p"] += 1
            r["gf"] += gf
            r["ga"] += ga
            if res == "H":
                r["w"] += 1
                r["pts"] += 3
            elif res == "D":
                r["d"] += 1
                r["pts"] += 1
            else:
                r["l"] += 1
    table = list(rows.values())
    for r in table:
        r["gd"] = r["gf"] - r["ga"]
    table.sort(key=lambda r: (-r["pts"], -r["gd"], -r["gf"]))
    for i, r in enumerate(table):
        r["rank"] = i + 1
    return table


def team_season_stats(matches: list, team: str, league: str, season: str = "2627"):
    """球队本赛季汇总：战绩、进球、xG（当赛季数据含 xG 时）。"""
    mine = [m for m in matches
            if m.get("season") == season and m["league"] == league
            and (m["home"] == team or m["away"] == team)]
    if not mine:
        return None
    s = {"p": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0,
         "xgf": 0.0, "xga": 0.0, "xg_n": 0}
    for m in mine:
        home_side = m["home"] == team
        gf = m["fthg"] if home_side else m["ftag"]
        ga = m["ftag"] if home_side else m["fthg"]
        res = team_result(m, team)
        s["p"] += 1
        s["gf"] += gf
        s["ga"] += ga
        if res == "W":
            s["w"] += 1
        elif res == "D":
            s["d"] += 1
        else:
            s["l"] += 1
        st = m.get("stats") or {}
        xg = st.get("hxg") if home_side else st.get("axg")
        xga = st.get("axg") if home_side else st.get("hxg")
        if xg is not None and xga is not None:
            s["xgf"] += xg
            s["xga"] += xga
            s["xg_n"] += 1
    s["pts"] = s["w"] * 3 + s["d"]
    s["gd"] = s["gf"] - s["ga"]
    s["gf_pg"] = round(s["gf"] / s["p"], 2)
    s["ga_pg"] = round(s["ga"] / s["p"], 2)
    if s["xg_n"]:
        s["xgf_pg"] = round(s["xgf"] / s["xg_n"], 2)
        s["xga_pg"] = round(s["xga"] / s["xg_n"], 2)
    return s


def implied_probabilities(odds: dict):
    """市场平均赔率 -> 去除水位后的隐含概率（全精度，归一化和为 1）。"""
    if not odds:
        return None
    try:
        inv = {k: 1.0 / odds[k] for k in ("home", "draw", "away")}
    except (TypeError, KeyError, ZeroDivisionError):
        return None
    s = sum(inv.values())
    return {k: v / s for k, v in inv.items()}
