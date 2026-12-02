# -*- coding: utf-8 -*-
"""实时数据层（可选）：football-data.org 免费 API。

提供三样 CSV 数据源没有的东西：
1. 比赛进行中的 LIVE 比分（当前比分 + 第几分钟）；
2. 数据源 CSV 更新前的最新完赛结果（当天刚结束的比赛）；
3. 更远的未来赛程（约未来 10 天，CSV 只给未来 3~4 天）。

未配置 FD_API_TOKEN 时本模块完全不参与，网站行为与之前完全一致（离线可用）。
免费版限额 10 次请求/分钟；每次拉取 5 个联赛 = 5 次请求，安全。
"""
import datetime as _dt
import json
import re
import time
import urllib.error
import urllib.request

import config as _cfg   # 用模块引用，运行时网页解锁 token 后立即生效
from config import BASE_DIR, CACHE_DIR, FD_API_BASE, LEAGUES
from src.loader import load_json, make_id, save_json

# 本地 CSV 联赛代号 -> football-data.org 联赛代号
API_CODE = {"E0": "PL", "D1": "BL1", "SP1": "PD", "I1": "SA", "F1": "FL1"}

# API 球队全名 -> 本地 CSV 队名（已用真实数据逐队核对，共 18 个例外）
OVERRIDES = {
    "Manchester City FC": "Man City",
    "Manchester United FC": "Man United",
    "1. FC Köln": "FC Koln",
    "FC Bayern München": "Bayern Munich",
    "Hamburger SV": "Hamburg",
    "Eintracht Frankfurt": "Ein Frankfurt",
    "Athletic Club": "Ath Bilbao",
    "Club Atlético de Madrid": "Ath Madrid",
    "RCD Espanyol de Barcelona": "Espanol",
    "Rayo Vallecano de Madrid": "Vallecano",
    "Real Betis Balompié": "Betis",
    "Real Sociedad de Fútbol": "Sociedad",
    "RC Deportivo La Coruña": "La Coruna",
    "Como 1907": "Como",
    "Olympique Lyonnais": "Lyon",
    "Paris Saint-Germain FC": "Paris SG",
    "Stade Rennais FC 1901": "Rennes",
    "Angers SCO": "Angers",
}

TEAM_CACHE = CACHE_DIR / "api_teams.json"      # 队名映射缓存（7 天有效）
LIVE_FILE = CACHE_DIR / "live.json"            # 实时数据缓存


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def _norm(s: str) -> str:
    """队名归一化：小写、去变音符号、去俱乐部缩写与地理后缀词。"""
    s = s.lower()
    for a, b in (("á", "a"), ("à", "a"), ("ä", "a"), ("â", "a"), ("ã", "a"),
                 ("é", "e"), ("è", "e"), ("ê", "e"), ("ë", "e"),
                 ("í", "i"), ("ì", "i"), ("î", "i"), ("ó", "o"), ("ò", "o"),
                 ("ô", "o"), ("ö", "o"), ("ú", "u"), ("ù", "u"), ("ü", "u"),
                 ("ñ", "n"), ("ç", "c"), ("ß", "ss"), ("'", ""), (".", "")):
        s = s.replace(a, b)
    s = s.replace("nottm", "nottingham")
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    tokens = {"fc", "cf", "ac", "as", "ssc", "us", "sv", "vfb", "vfl", "rcd",
              "rc", "cd", "ca", "ud", "tsg", "fsv", "afc", "hsc", "estac",
              "losc", "ogc", "acf", "sc", "bv", "hsv", "bsc", "rsc",
              "city", "united", "town", "county", "albion", "hove",
              "wanderers", "rovers", "hotspur", "athletic"}
    return " ".join(w for w in s.split() if w not in tokens)


def _api_get(path: str, retries: int = 3) -> dict:
    """带限速重试的 API 请求：遇到 429（10 次/分钟限额）等待后重试。"""
    last_exc = None
    for attempt in range(retries):
        req = urllib.request.Request(
            f"{FD_API_BASE}{path}", headers={"X-Auth-Token": _cfg.FD_API_TOKEN}
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code == 429:
                time.sleep(15 * (attempt + 1))   # 429：退避等待后重试
                continue
            raise
        except Exception as exc:
            last_exc = exc
            time.sleep(5)
    raise last_exc


def _minute_from_kickoff(utc: str) -> int:
    """API 未提供 minute 字段时，按开球时间推算当前分钟数（0~150）。"""
    try:
        kickoff = _dt.datetime.fromisoformat(utc.replace("Z", "+00:00"))
        now = _dt.datetime.now(_dt.timezone.utc)
        return max(0, min(150, int((now - kickoff).total_seconds() // 60)))
    except Exception:
        return 0


def _uk_from_utc(utc: str):
    """API 的 UTC 时间 -> 英国当地时间（冬令时 +0 / 夏令时 +1），返回 (date, time)。"""
    dt = _dt.datetime.fromisoformat(utc.replace("Z", "+00:00"))
    d = dt.date()

    def last_sunday(year, month):
        if month == 12:
            last = _dt.date(year + 1, 1, 1) - _dt.timedelta(days=1)
        else:
            last = _dt.date(year, month + 1, 1) - _dt.timedelta(days=1)
        return last - _dt.timedelta(days=(last.weekday() - 6) % 7)

    start = last_sunday(d.year, 3)
    end = last_sunday(d.year, 10)
    offset = 1 if start <= d < end else 0
    uk = dt + _dt.timedelta(hours=offset)
    return uk.strftime("%Y-%m-%d"), uk.strftime("%H:%M")


# ---------------------------------------------------------------------------
# 队名映射
# ---------------------------------------------------------------------------
def team_mapping() -> dict:
    """API 队名 -> 本地队名 的映射；首次构建后缓存 7 天。

    同时收集各队队徽图片地址，写入：
    - data/cache/api_teams.json（缓存，含 crests）
    - data/crests.json（随仓库提交，无 key 的同学也能显示队徽）
    """
    cached = load_json(TEAM_CACHE)
    if cached and time.time() - cached.get("ts", 0) < 7 * 24 * 3600:
        return cached["map"]

    # 本地球队全集（三个赛季 + 未来赛程中出现过的所有队名）
    universe = set()
    try:
        from src.loader import load_raw_fixtures, load_raw_matches
        from config import RAW_DIR
        for m in load_raw_matches(RAW_DIR):
            universe.add(m["home"])
            universe.add(m["away"])
        for f in load_raw_fixtures(RAW_DIR):
            universe.add(f["home"])
            universe.add(f["away"])
    except Exception:
        pass

    norm_index = {}
    for t in universe:
        norm_index.setdefault(_norm(t), []).append(t)

    mapping = {}
    crests = {}
    for code in LEAGUES:
        try:
            data = _api_get(f"/competitions/{API_CODE[code]}/teams")
        except Exception:
            continue
        for t in data.get("teams", []):
            name = t["name"]
            crest = t.get("crest") or f"https://crests.football-data.org/{t['id']}.png"
            if name in OVERRIDES:
                mapping[name] = OVERRIDES[name]
                crests[OVERRIDES[name]] = crest
                continue
            matched = None
            for cand in (name, t.get("shortName", ""), t.get("tla", "")):
                hits = norm_index.get(_norm(cand), [])
                if len(hits) == 1:
                    matched = hits[0]
                    break
            if matched:
                mapping[name] = matched
                crests[matched] = crest
        time.sleep(1.5)  # 免费版 10 次/分钟，留足余量
    save_json({"ts": time.time(), "map": mapping, "crests": crests}, TEAM_CACHE)
    try:
        save_json(crests, BASE_DIR / "data" / "crests.json")  # 提交到仓库的队徽映射
    except Exception:
        pass
    return mapping


# ---------------------------------------------------------------------------
# 拉取实时数据
# ---------------------------------------------------------------------------
def fetch_live() -> dict:
    """拉取未来 10 天 + 昨天以来的比赛（含 LIVE），写 data/cache/live.json。

    返回统计：{"updated_at", "n_matches", "n_live", "n_finished"}
    失败（无 token / 断网 / 超限）返回 {"error": ...}，不影响网站现有数据。
    """
    if not _cfg.FD_API_TOKEN:
        return {"error": "未配置 FD_API_TOKEN（secret.py 或输入共享密码解锁）"}
    try:
        mapping = team_mapping()
    except Exception as exc:
        return {"error": f"队名映射获取失败: {exc}"}

    today = _dt.date.today()
    d_from = (today - _dt.timedelta(days=1)).isoformat()
    d_to = (today + _dt.timedelta(days=10)).isoformat()

    records = []
    n_live = 0
    n_finished = 0
    for code in LEAGUES:
        try:
            # 不按状态过滤，直接用日期窗口拉取，再按状态归类
            # （v4 状态：TIMED/SCHEDULED 未开赛、IN_PLAY 进行中、PAUSED 暂停、FINISHED 完赛）
            data = _api_get(
                f"/competitions/{API_CODE[code]}/matches"
                f"?dateFrom={d_from}&dateTo={d_to}"
            )
        except Exception:
            continue
        for m in data.get("matches", []):
            home = mapping.get(m["homeTeam"]["name"])
            away = mapping.get(m["awayTeam"]["name"])
            if not home or not away:
                continue  # 映射失败的场次跳过（不影响其他场次）
            api_status = m["status"]
            date_, time_ = _uk_from_utc(m["utcDate"])
            rec = {
                "id": make_id(code, date_, home, away),
                "league": code,
                "date": date_,
                "time": time_,
                "home": home,
                "away": away,
            }
            if api_status == "FINISHED":
                ft = m["score"]["fullTime"] or {}
                ht = m["score"]["halfTime"] or {}
                fthg = ft.get("home")
                ftag = ft.get("away")
                if fthg is None or ftag is None:
                    continue
                rec["status"] = "FINISHED"
                rec["fthg"] = fthg
                rec["ftag"] = ftag
                if ht.get("home") is not None and ht.get("away") is not None:
                    rec["ht_hg"] = ht["home"]
                    rec["ht_ag"] = ht["away"]
                rec["ftr"] = "H" if fthg > ftag else ("D" if fthg == ftag else "A")
                n_finished += 1
            elif api_status in ("IN_PLAY", "PAUSED"):
                ft = m["score"]["fullTime"] or {}
                fthg = ft.get("home")
                ftag = ft.get("away")
                if fthg is None or ftag is None:
                    continue
                rec["status"] = "LIVE"
                rec["fthg"] = fthg
                rec["ftag"] = ftag
                minute = m.get("minute")
                if not minute:
                    minute = _minute_from_kickoff(m["utcDate"])
                rec["minute"] = minute
                n_live += 1
            elif api_status in ("TIMED", "SCHEDULED"):
                rec["status"] = "SCHEDULED"
            else:
                continue  # POSTPONED / CANCELLED 等状态直接跳过
            records.append(rec)
        time.sleep(1.5)  # 限速保护

    payload = {
        "updated_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "n_matches": len(records),
        "n_live": n_live,
        "n_finished": n_finished,
        "matches": records,
    }
    save_json(payload, LIVE_FILE)
    return {k: payload[k] for k in ("updated_at", "n_matches", "n_live", "n_finished")}
