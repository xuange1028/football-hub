# -*- coding: utf-8 -*-
"""中文文案生成：前瞻、赛果总结、预测解读（数据驱动的模板文案）。

这是“AI 文案”的保底实现——不依赖任何外部 API；
配置了 LLM_API_KEY 时，比赛页可另外生成大模型深度分析。
"""
from src.stats import team_result
from src.team_names import cn


def ftr_cn(ftr: str) -> str:
    return {"H": "主胜", "D": "平局", "A": "客胜"}.get(ftr, ftr)


def form_cn(form: list) -> str:
    """['W','W','D','L'] -> '胜 胜 平 负'。"""
    return " ".join({"W": "胜", "D": "平", "L": "负"}.get(x, x) for x in form)


def score_str(m: dict) -> str:
    """'利物浦 4-0 曼联（半场 2-0）'。"""
    base = f"{cn(m['home'])} {m['fthg']}-{m['ftag']} {cn(m['away'])}"
    if "ht_hg" in m:
        base += f"（半场 {m['ht_hg']}-{m['ht_ag']}）"
    return base


def stats_sentence(m: dict) -> str:
    """用技术统计生成一句中文描述（射门/xG/角球，缺省列自动跳过）。"""
    st = m.get("stats") or {}
    parts = []
    if "hs" in st and "as" in st:
        parts.append(f"射门 {int(st['hs'])}-{int(st['as'])}")
    if "hst" in st and "ast" in st:
        parts.append(f"射正 {int(st['hst'])}-{int(st['ast'])}")
    if "hxg" in st and "axg" in st:
        parts.append(f"预期进球 {st['hxg']:.2f}-{st['axg']:.2f}")
    if "hc" in st and "ac" in st:
        parts.append(f"角球 {int(st['hc'])}-{int(st['ac'])}")
    if "hy" in st and "ay" in st:
        parts.append(f"黄牌 {int(st['hy'])}-{int(st['ay'])}")
    return "，".join(parts) if parts else ""


def prediction_paragraph(pred: dict, home: str, away: str) -> str:
    """把预测 dict 转成一段中文解读。"""
    lines = [
        f"预期进球：{cn(home)} {pred['exp_goals_home']} - {pred['exp_goals_away']} {cn(away)}",
        f"胜平负概率：主胜 {pred['win'] * 100:.1f}% / 平局 {pred['draw'] * 100:.1f}% / 客胜 {pred['loss'] * 100:.1f}%",
        f"最可能比分：{pred['most_likely']}（概率 {pred['most_likely_prob'] * 100:.1f}%）",
        f"其他高概率比分：" + "、".join(f"{s} {p * 100:.1f}%" for s, p in pred["top_scores"][1:]),
        f"大小球：大 2.5 球 {pred['over25'] * 100:.1f}% / 小 2.5 球 {pred['under25'] * 100:.1f}%",
    ]
    return "\n".join(lines)


def preview_text(match, home_recent, away_recent, home_form, away_form, h2h_list,
                 pred, table, odds_implied, ratings) -> str:
    """生成赛前前瞻（纯数据驱动）。"""
    home, away = match["home"], match["away"]
    lines = []

    lines.append("【近期状态】")
    for team, form, recent in ((home, home_form, home_recent),
                               (away, away_form, away_recent)):
        line = f"{cn(team)}：近 {len(form)} 场 {form_cn(form)}。"
        if recent:
            latest = recent[0]
            line += f" 上一场：{latest['date']} {score_str(latest)}。"
        lines.append(line)
    lines.append("")

    lines.append("【交锋记录】")
    if h2h_list:
        hw = sum(1 for m in h2h_list if team_result(m, home) == "W")
        hd = sum(1 for m in h2h_list if team_result(m, home) == "D")
        hl = sum(1 for m in h2h_list if team_result(m, home) == "L")
        lines.append(f"双方近 {len(h2h_list)} 次交锋：{cn(home)} {hw} 胜 {hd} 平 {hl} 负。")
        latest = h2h_list[0]
        lines.append(f"最近一次：{latest['date']} {score_str(latest)}。")
    else:
        lines.append("两队近期没有交锋记录。")
    lines.append("")

    lines.append("【实力与排名】")
    hr = next((r for r in table if r["team"] == home), None)
    ar = next((r for r in table if r["team"] == away), None)
    if hr:
        lines.append(f"联赛排名：{cn(home)} 第 {hr['rank']} 位（{hr['pts']} 分），"
                     f"{cn(away)} 第 {ar['rank'] if ar else '-'} 位（{ar['pts'] if ar else '-'} 分）。")
    eh, ea = ratings.get(home), ratings.get(away)
    if eh and ea:
        lines.append(f"Elo 评分：{cn(home)} {eh:.0f} vs {cn(away)} {ea:.0f}"
                     f"（差值 {eh - ea:+.0f}，含主场优势）。")
    if odds_implied:
        lines.append(f"市场平均赔率隐含概率：主胜 {odds_implied['home'] * 100:.1f}% / "
                     f"平 {odds_implied['draw'] * 100:.1f}% / 客胜 {odds_implied['away'] * 100:.1f}%。")
    lines.append("")

    lines.append("【模型预测】")
    lines.append(prediction_paragraph(pred, home, away))
    return "\n".join(lines)


def report_text(m, pred_before=None) -> str:
    """生成赛后总结（数据驱动 + 可选赛前预测对比）。"""
    home, away = m["home"], m["away"]
    lines = []
    lines.append("【赛果】")
    lines.append(f"{m['date']}　{score_str(m)}")
    st_line = stats_sentence(m)
    if st_line:
        lines.append(f"数据：{st_line}。")
    st = m.get("stats") or {}
    if "hxg" in st and "axg" in st:
        diff = st["hxg"] - st["axg"]
        if diff > 1.0:
            note = f"{cn(home)} 的预期进球大幅领先，获胜实至名归；"
        elif diff < -1.0:
            note = f"{cn(away)} 的预期进球明显更高，客队的胜利更有说服力；"
        else:
            note = "双方预期进球接近，比赛过程较为均衡；"
        lines.append(f"解读：{note}")
    lines.append("")

    if pred_before:
        lines.append("【赛前模型预测 vs 实际】")
        lines.append(f"赛前预测：主胜 {pred_before['win'] * 100:.1f}% / "
                     f"平 {pred_before['draw'] * 100:.1f}% / 客胜 {pred_before['loss'] * 100:.1f}%，"
                     f"最可能比分 {pred_before['most_likely']}。")
        actual = {"H": "主胜", "D": "平局", "A": "客胜"}[m["ftr"]]
        verdict = "方向判断正确 ✓" if pred_before["correct"] else "方向判断失误 ✗"
        lines.append(f"实际结果：{actual} {m['fthg']}-{m['ftag']} —— 模型{verdict}。")
    return "\n".join(lines)
