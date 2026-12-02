# -*- coding: utf-8 -*-
"""数据加载模块。

职责：
1. 解析 football-data.co.uk 的 CSV —— 历史赛果（各联赛赛季文件）与未来赛程（fixtures.csv）；
2. 把每条比赛统一成 dict 记录，方便后续统计与网页展示；
3. 提供 JSON 序列化/反序列化，应用启动时优先读“缓存目录”，
   没有则读“内置示例数据目录”，保证断网、无 API key 也能运行。

比赛记录字段（历史赛果）：
    id, league, date, time, home, away, status="FINISHED",
    fthg, ftag, ftr(全场: H主胜/D平/A客胜),
    ht_hg, ht_ag(半场), stats={hxg, axg, hs, as, hst, ast, hc, ac, ...}
未来赛程记录字段：
    id, league, date, time, home, away, status="SCHEDULED",
    odds={home, draw, away}（市场平均赔率，可能为空）
"""
import csv
import json
from datetime import date, datetime, timedelta
from pathlib import Path

from config import LEAGUES, SEASONS, RAW_DIR, SAMPLE_DIR, CACHE_DIR

# CSV 中的技术统计列 -> 记录字段名（旧赛季可能缺少 xG 等列，需防御处理）
STAT_COLUMNS = {
    "HxG": "hxg", "AxG": "axg",
    "HS": "hs", "AS": "as",
    "HST": "hst", "AST": "ast",
    "HC": "hc", "AC": "ac",
    "HF": "hf", "AF": "af",
    "HY": "hy", "AY": "ay",
    "HR": "hr", "AR": "ar",
}


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def parse_uk_date(s: str) -> str:
    """'21/08/2026' -> '2026-08-21'（ISO 格式，方便字符串排序）。"""
    d, m, y = s.split("/")
    return f"{y}-{m}-{d}"


def slug(s: str) -> str:
    """把队名变成 URL 安全的片段：Nott'm Forest -> Nottm-Forest。

    先去掉撇号（避免出现 Nott-m-Forest 这种碎段），再把其余非字母数字换成 '-'。
    """
    cleaned = s.replace("'", "")
    return "".join(ch if ch.isalnum() else "-" for ch in cleaned).strip("-")


def make_id(league: str, date_: str, home: str, away: str) -> str:
    """比赛唯一 id：联赛-日期-主队-客队。"""
    return f"{league}-{date_}-{slug(home)}-{slug(away)}"


def _to_float(v):
    """安全转 float，空串/异常返回 None。"""
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _to_int(v):
    """安全转 int，空串/异常返回 None。"""
    if v is None or v == "":
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _last_sunday(year: int, month: int) -> date:
    """某年某月的最后一个周日（用于英国夏令时边界）。"""
    if month == 12:
        last_day = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        last_day = date(year, month + 1, 1) - timedelta(days=1)
    return last_day - timedelta(days=(last_day.weekday() - 6) % 7)


def beijing_kickoff(match: dict, with_year: bool = False) -> str:
    """把比赛时间（源数据为英国时间）转成北京时间显示。

    英国冬令时 UTC+0、夏令时(3月最后一个周日~10月最后一个周日)UTC+1，
    因此北京时间 = 英国时间 +8 或 +7 小时。
    with_year=False 返回 "11-29 23:30"；True 返回 "2026-11-29 23:30"（跨赛季列表用）。
    """
    t = match.get("time") or "00:00"
    naive = datetime.fromisoformat(f"{match['date']}T{t}")
    offset = 7 if _last_sunday(naive.year, 3) <= naive.date() < _last_sunday(naive.year, 10) else 8
    bj = naive + timedelta(hours=offset)
    return bj.strftime("%Y-%m-%d %H:%M" if with_year else "%m-%d %H:%M")


def sort_key(match: dict) -> str:
    """按 日期+时间+id 稳定排序。"""
    return f"{match['date']} {match.get('time') or '00:00'} {match['id']}"


# ---------------------------------------------------------------------------
# CSV 解析
# ---------------------------------------------------------------------------
def parse_season_csv(path, league: str, season: str) -> list:
    """解析一个联赛一个赛季的 CSV，只保留已完赛（有 FTR）的比赛。"""
    out = []
    # utf-8-sig：数据源文件可能带 UTF-8 BOM，会自动剥离，否则首列名会变成 "\ufeffDiv"
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        for row in csv.DictReader(fh):
            ftr = (row.get("FTR") or "").strip()
            if ftr not in ("H", "D", "A"):
                continue  # 跳过未开赛的场次（这些场次由 fixtures.csv 负责）
            date_ = parse_uk_date(row["Date"])
            fthg = _to_int(row.get("FTHG"))
            ftag = _to_int(row.get("FTAG"))
            if fthg is None or ftag is None:
                continue  # 数据源偶有缺失场次，跳过
            stats = {}
            for src, dst in STAT_COLUMNS.items():
                v = _to_float(row.get(src))
                if v is not None:
                    stats[dst] = v
            m = {
                "id": make_id(league, date_, row["HomeTeam"], row["AwayTeam"]),
                "league": league,
                "season": season,
                "date": date_,
                "time": (row.get("Time") or "").strip(),
                "home": row["HomeTeam"],
                "away": row["AwayTeam"],
                "status": "FINISHED",
                "fthg": fthg,
                "ftag": ftag,
                "ftr": ftr,
                "stats": stats,
            }
            ht_hg = _to_int(row.get("HTHG"))
            ht_ag = _to_int(row.get("HTAG"))
            if ht_hg is not None and ht_ag is not None:
                m["ht_hg"] = ht_hg
                m["ht_ag"] = ht_ag
            out.append(m)
    return out


def parse_fixtures_csv(path) -> list:
    """解析 fixtures.csv（未来赛程），只保留五大联赛的场次，附带市场平均赔率。"""
    out = []
    # utf-8-sig：数据源文件可能带 UTF-8 BOM，会自动剥离
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
        for row in csv.DictReader(fh):
            league = (row.get("Div") or "").strip()
            if league not in LEAGUES:
                continue
            date_ = parse_uk_date(row["Date"])
            odds = {
                "home": _to_float(row.get("AvgH")),
                "draw": _to_float(row.get("AvgD")),
                "away": _to_float(row.get("AvgA")),
            }
            if all(v is None for v in odds.values()):
                odds = None
            out.append({
                "id": make_id(league, date_, row["HomeTeam"], row["AwayTeam"]),
                "league": league,
                "date": date_,
                "time": (row.get("Time") or "").strip(),
                "home": row["HomeTeam"],
                "away": row["AwayTeam"],
                "status": "SCHEDULED",
                "odds": odds,
            })
    return out


def load_raw_matches(raw_dir=RAW_DIR) -> list:
    """读取全部原始赛季 CSV，合并、去重、按时间排序。"""
    by_id = {}
    for season in SEASONS:
        for league in LEAGUES:
            path = raw_dir / f"{season}-{league}.csv"
            if not path.exists():
                continue
            for m in parse_season_csv(path, league, season):
                by_id.setdefault(m["id"], m)  # 同 id 只保留最先读到的（较新赛季优先）
    matches = list(by_id.values())
    matches.sort(key=sort_key)
    return matches


def load_raw_fixtures(raw_dir=RAW_DIR) -> list:
    """读取 fixtures.csv 中的未来赛程。"""
    path = raw_dir / "fixtures.csv"
    if not path.exists():
        return []
    fixtures = parse_fixtures_csv(path)
    fixtures.sort(key=sort_key)
    return fixtures


# ---------------------------------------------------------------------------
# JSON 持久化
# ---------------------------------------------------------------------------
def save_json(obj, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)


def load_json(path):
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def load_dataset(data_dir) -> dict:
    """从一个数据目录加载 {matches, fixtures, meta}。

    应用启动时调用：优先 CACHE_DIR（刷新过的最新数据），回退 SAMPLE_DIR（内置示例）。
    """
    data_dir = Path(data_dir or SAMPLE_DIR)
    return {
        "matches": load_json(data_dir / "matches.json") or [],
        "fixtures": load_json(data_dir / "fixtures.json") or [],
        "meta": load_json(data_dir / "meta.json") or {},
    }


def resolve_data_dir() -> str:
    """运行时优先使用缓存目录，否则使用内置示例数据目录。"""
    if (CACHE_DIR / "matches.json").exists():
        return str(CACHE_DIR)
    return str(SAMPLE_DIR)
