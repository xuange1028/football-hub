# -*- coding: utf-8 -*-
"""赛事先知 —— Flask 网站入口。

启动：python app.py  ->  浏览器打开 http://127.0.0.1:5000
"""
import datetime as _dt
import sys
import threading
import time
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request

import config as cfg   # 模块引用：网页输入密码解锁 token 后立即生效
from config import (AUTO_REFRESH_HOURS, BASE_DIR, CACHE_DIR, LIVE_POLL_SECONDS,
                    LLM_API_KEY, RAW_DIR, WATCH_LINK, LEAGUES)
from src.backtest import run_backtest
from src.builder import build_dataset
from src.elo import compute_elo, elo_ranking
from src.fetcher import download_raw
from src.live import fetch_live
from src.llm import generate_analysis
from src.vault import VAULT_FILE, decrypt_token
from src.loader import (beijing_kickoff, load_dataset, load_json,
                        resolve_data_dir, slug, sort_key)
from src.poisson import CURRENT_SEASON, league_averages, predict, team_strengths
from src.stats import (form_string, h2h, implied_probabilities, league_table,
                       recent_matches, team_result, team_season_stats)
from src.summary import ftr_cn, prediction_paragraph, preview_text, report_text
from src.team_names import cn

app = Flask(__name__)
# 模板自动重载：必须【先设配置再访问 jinja_env】（访问时环境即创建，之后改配置无效）
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.jinja_env.auto_reload = True
app.jinja_env.filters["slug"] = slug  # 模板里 {{ name|slug }} 生成 URL 片段
# 注册为 Jinja 全局：所有模板（包括 import 的宏）都能直接使用这些函数
app.jinja_env.globals.update({
    "LEAGUES": LEAGUES,
    "cn": cn,
    "bjk": beijing_kickoff,
    "ftr_cn": ftr_cn,
    "team_result": team_result,   # 宏里按“某队视角”显示胜/平/负
})


def _crest(team):
    """球队队徽图片地址（无则返回空串，模板里跳过显示）。"""
    return DATA.crests.get(team, "")


_WEEK_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _date_label(d: str) -> str:
    """日期 -> 中文标签：今天 / 明天 / 后天 / 昨天 / 11月30日 周日。"""
    try:
        dd = _dt.date.fromisoformat(d)
    except ValueError:
        return d
    delta = (dd - _dt.date.today()).days
    if delta == 0:
        return "今天"
    if delta == 1:
        return "明天"
    if delta == 2:
        return "后天"
    if delta == -1:
        return "昨天"
    return f"{dd.month}月{dd.day}日 {_WEEK_CN[dd.weekday()]}"


app.jinja_env.globals["crest"] = _crest
app.jinja_env.globals["date_label"] = _date_label
app.jinja_env.globals["MIGU_URL"] = WATCH_LINK   # 看球入口（咪咕视频体育频道）


# ---------------------------------------------------------------------------
# 全局数据：启动时构建一次；“刷新数据”后重建
# ---------------------------------------------------------------------------
class DataStore:
    """把磁盘上的 JSON 数据集加载为内存对象，并预计算模型结果。

    self.matches / self.fixtures 是“视图”：在基础数据集之上叠加了实时层
    （LIVE 比分、当日新赛果、API 提供的更远赛程），供所有路由使用。
    """

    def __init__(self):
        self.dataset = {}
        self.live = {}
        self.matches = []
        self.fixtures = []
        self.live_by_id = {}
        self.ratings = {}
        self.strengths = {}
        self.avg = {}
        self.predictions = {}
        self.backtest = {}
        self.bt_by_id = {}
        self.match_by_id = {}
        self.fixture_by_id = {}
        self.team_slug = {}
        self.elo_rank = {}
        self.build()

    def build(self):
        self.dataset = load_dataset(resolve_data_dir())
        base_matches = self.dataset["matches"]
        base_fixtures = self.dataset["fixtures"]

        # ---------- 实时层（可选，未配置 API key 时 live.json 不存在） ----------
        self.live = load_json(CACHE_DIR / "live.json") or {}
        live_records = self.live.get("matches", [])
        self.live_by_id = {r["id"]: r for r in live_records}

        # 1) API 里已完赛、但 CSV 还没有的比赛 → 并入赛果视图
        finished_ids = {m["id"] for m in base_matches}
        self.matches = list(base_matches)
        for r in live_records:
            if r["status"] == "FINISHED" and r["id"] not in finished_ids:
                r = dict(r)
                r["season"] = CURRENT_SEASON   # 今天的比赛属于当前赛季
                self.matches.append(r)
                finished_ids.add(r["id"])
        self.matches.sort(key=sort_key)

        # 2) 赛程视图：LIVE 场次带上当前比分；已完赛的移出“未来赛程”；
        #    API 提供的更远场次补充进来
        seen = set()
        self.fixtures = []
        for f in base_fixtures:
            lr = self.live_by_id.get(f["id"])
            if lr and lr["status"] == "FINISHED":
                continue
            merged = dict(f)
            if lr:
                merged.update(lr)      # status -> LIVE，附带当前比分与分钟数
            self.fixtures.append(merged)
            seen.add(f["id"])
        for r in live_records:
            if r["id"] not in seen and r["status"] in ("SCHEDULED", "LIVE"):
                self.fixtures.append(r)
        self.fixtures.sort(key=sort_key)

        # ---------- 模型 ----------
        matches, fixtures = self.matches, self.fixtures
        self.ratings = compute_elo(matches)
        self.strengths = team_strengths(matches, current_season=CURRENT_SEASON)
        self.avg = league_averages(matches)
        self.match_by_id = {m["id"]: m for m in matches}
        self.fixture_by_id = {f["id"]: f for f in fixtures}
        # 未来赛程的预测（启动时一次性算好，页面秒开）
        self.predictions = {
            f["id"]: predict(f["home"], f["away"], f["league"],
                             self.ratings, self.strengths, self.avg)
            for f in fixtures
        }
        # 回测结果：优先读构建时保存好的 JSON（省时间）
        bt = load_json(Path(resolve_data_dir()) / "backtest.json")
        if not bt:
            bt = run_backtest(matches)
        self.backtest = bt or {}
        self.bt_by_id = {r["id"]: r for r in self.backtest.get("matches", [])}
        # 全部球队（含历史赛季球队），slug -> 原名，用于 /team/<slug>
        teams = {m["home"] for m in matches} | {m["away"] for m in matches}
        teams |= {f["home"] for f in fixtures} | {f["away"] for f in fixtures}
        self.team_slug = {slug(t): t for t in teams}
        self.elo_rank = {team: rank for rank, team, _ in elo_ranking(self.ratings)}
        # 队徽映射：优先仓库内提交的 crests.json，缓存里有更全的则覆盖
        self.crests = load_json(BASE_DIR / "data" / "crests.json") or {}
        cached_teams = load_json(CACHE_DIR / "api_teams.json")
        if cached_teams and cached_teams.get("crests"):
            self.crests = {**self.crests, **cached_teams["crests"]}


DATA = DataStore()


def _today() -> str:
    return _dt.date.today().isoformat()


# ---------------------------------------------------------------------------
# 模板全局工具
# ---------------------------------------------------------------------------
@app.context_processor
def inject_globals():
    # 只有随请求变化的数据需要 context processor
    return {
        "meta": DATA.dataset.get("meta", {}),
        "live": DATA.live,                              # 实时层信息
        "live_enabled": bool(cfg.FD_API_TOKEN),         # 实时比分是否已解锁
        "vault_exists": VAULT_FILE.exists(),            # 仓库是否带有加密 Token
    }


# ---------------------------------------------------------------------------
# 路由
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    matches = DATA.matches
    fixtures = DATA.fixtures
    today = _today()

    upcoming = [f for f in fixtures if f["date"] >= today]
    upcoming.sort(key=sort_key)
    next_few = [f for f in upcoming if f["date"] == today]   # 首页只显示今天的比赛

    # 各联赛未来赛程（前 3 场）
    by_league = {}
    for code in LEAGUES:
        lst = sorted((f for f in upcoming if f["league"] == code), key=sort_key)
        by_league[code] = lst[:3]

    # 最近 3 天赛果（混合联赛，最多 10 场）
    recent = [m for m in matches
              if m["date"] >= (_dt.date.today() - _dt.timedelta(days=3)).isoformat()]
    recent.sort(key=sort_key, reverse=True)
    recent = recent[:10]

    return render_template("index.html",
                           next_few=next_few, upcoming_total=len(upcoming),
                           by_league=by_league, recent=recent,
                           predictions=DATA.predictions)


@app.route("/schedule")
def schedule():
    """完整赛程：全部未来比赛，按日期分组。"""
    fixtures = sorted(DATA.fixtures, key=sort_key)
    today = _today()
    upcoming = [f for f in fixtures if f["date"] >= today]
    return render_template("schedule.html", upcoming=upcoming,
                           predictions=DATA.predictions)


@app.route("/league/<code>")
def league(code):
    if code not in LEAGUES:
        abort(404)
    matches = DATA.matches
    fixtures = DATA.fixtures
    table = league_table(matches, code, season=CURRENT_SEASON)

    upcoming = [f for f in fixtures if f["league"] == code and f["date"] >= _today()]
    upcoming.sort(key=sort_key)

    results = [m for m in matches if m["league"] == code]
    results.sort(key=sort_key, reverse=True)
    results = results[:10]

    # 积分榜每队近 5 场状态（FotMob 风格的小圆点）
    table_forms = {r["team"]: form_string(matches, r["team"], 5) for r in table}

    return render_template("league.html", code=code, league=LEAGUES[code],
                           table=table, table_forms=table_forms,
                           upcoming=upcoming, results=results,
                           predictions=DATA.predictions)


@app.route("/match/<mid>")
def match(mid):
    fx = DATA.fixture_by_id.get(mid)
    m = DATA.match_by_id.get(mid)
    if fx is None and m is None:
        abort(404)
    matches = DATA.matches

    if fx is not None:
        # ---------- 赛前：前瞻 + 预测（LIVE 场次额外显示当前走势） ----------
        pred = predict(fx["home"], fx["away"], fx["league"],
                       DATA.ratings, DATA.strengths, DATA.avg, with_matrix=True)
        matrix_max = max(max(row) for row in pred["matrix"]) or 1e-9
        home_recent = recent_matches(matches, fx["home"], 5, before=fx["date"])
        away_recent = recent_matches(matches, fx["away"], 5, before=fx["date"])
        home_form = form_string(matches, fx["home"], 5, before=fx["date"])
        away_form = form_string(matches, fx["away"], 5, before=fx["date"])
        h2h_list = h2h(matches, fx["home"], fx["away"], 10)
        table = league_table(matches, fx["league"], season=CURRENT_SEASON)
        odds_implied = implied_probabilities(fx.get("odds"))
        preview = preview_text(fx, home_recent, away_recent, home_form, away_form,
                               h2h_list, pred, table, odds_implied, DATA.ratings)

        ai_path = CACHE_DIR / "ai" / f"{mid}.txt"
        ai_text = ai_path.read_text(encoding="utf-8") if ai_path.exists() else None

        kind = "live" if fx.get("status") == "LIVE" else "preview"
        return render_template("match.html", match=fx, kind=kind, pred=pred,
                               matrix_max=matrix_max, preview=preview,
                               home_form=home_form, away_form=away_form,
                               home_recent=home_recent, away_recent=away_recent,
                               h2h_list=h2h_list, table=table, odds_implied=odds_implied,
                               ai_text=ai_text, llm_enabled=bool(LLM_API_KEY),
                               ai_error=request.args.get("ai_error"))

    # ---------- 赛后：总结 + 赛前预测对比 ----------
    bt_entry = DATA.bt_by_id.get(mid)
    report = report_text(m, bt_entry)
    st = m.get("stats") or {}
    return render_template("match.html", match=m, kind="result",
                           report=report, stats=st, bt_entry=bt_entry,
                           table=league_table(matches, m["league"], season=CURRENT_SEASON))


@app.route("/match/<mid>/ai", methods=["POST"])
def match_ai(mid):
    """为一场未开始的比赛调用大模型生成深度分析（可选功能）。"""
    fx = DATA.fixture_by_id.get(mid)
    if fx is None:
        abort(404)
    if not LLM_API_KEY:
        return redirect(f"/match/{mid}")
    pred = DATA.predictions.get(mid, {})
    prompt = (
        f"比赛：{cn(fx['home'])} vs {cn(fx['away'])}"
        f"（{LEAGUES[fx['league']]['name']}，北京时间 {beijing_kickoff(fx)}）\n"
        + prediction_paragraph(pred, fx["home"], fx["away"])
    )
    text = generate_analysis(prompt)
    if text:
        ai_dir = CACHE_DIR / "ai"
        ai_dir.mkdir(parents=True, exist_ok=True)
        (ai_dir / f"{mid}.txt").write_text(text, encoding="utf-8")
        return redirect(f"/match/{mid}")
    return redirect(f"/match/{mid}?ai_error=1")


def _team_league(name: str):
    """球队当前所在联赛（取最近一次出场记录）。"""
    for m in reversed(DATA.matches):
        if m["home"] == name or m["away"] == name:
            return m["league"]
    return None


@app.route("/search")
def search():
    """球队搜索：支持中文名/英文名/片段（如“曼”、“man”、“曼联”）。"""
    q = (request.args.get("q") or "").strip()
    if not q:
        return redirect("/")
    ql = q.lower().replace("-", " ")

    # 精确命中（中英文名完全一致）→ 直接跳转球队主页
    exact = [t for t in DATA.team_slug.values()
             if t.lower() == ql or cn(t).lower() == ql]
    if len(exact) == 1:
        return redirect(f"/team/{slug(exact[0])}")

    # 模糊匹配
    matched = sorted(t for t in DATA.team_slug.values()
                     if ql in t.lower() or ql in cn(t).lower())
    results = []
    for team in matched[:20]:
        league = _team_league(team)
        if league is None:
            continue
        table = league_table(DATA.matches, league, season=CURRENT_SEASON)
        row = next((r for r in table if r["team"] == team), None)
        results.append({
            "team": team,
            "league": league,
            "league_name": LEAGUES[league]["name"],
            "rank": row["rank"] if row else None,
            "pts": row["pts"] if row else None,
            "elo": round(DATA.ratings.get(team, 0)),
            "form": form_string(DATA.matches, team, 5),
        })
    return render_template("search.html", q=q, results=results)


@app.route("/team/<tslug>")
def team(tslug):
    name = DATA.team_slug.get(tslug)
    if name is None:
        abort(404)
    matches = DATA.matches
    league = _team_league(name)
    if league is None:
        abort(404)
    stats = team_season_stats(matches, name, league, CURRENT_SEASON)
    recent = recent_matches(matches, name, 15)
    form = form_string(matches, name, 5)
    upcoming = [f for f in DATA.fixtures
                if f["home"] == name or f["away"] == name]
    upcoming.sort(key=sort_key)
    table = league_table(matches, league, season=CURRENT_SEASON)
    rank = next((r["rank"] for r in table if r["team"] == name), None)
    elo = DATA.ratings.get(name)
    elo_rk = DATA.elo_rank.get(name)
    return render_template("team.html", team=name, tslug=tslug, league=league,
                           league_name=LEAGUES[league]["name"], stats=stats,
                           recent=recent, form=form, upcoming=upcoming, table=table,
                           rank=rank, elo=elo, elo_rk=elo_rk,
                           n_teams=len(DATA.elo_rank), predictions=DATA.predictions)


@app.route("/predictions")
def predictions():
    fixtures = sorted(DATA.fixtures, key=sort_key)
    rows = []
    for f in fixtures:
        pred = DATA.predictions.get(f["id"])
        odds_implied = implied_probabilities(f.get("odds"))
        rows.append((f, pred, odds_implied))
    return render_template("predictions.html", rows=rows)


@app.route("/about")
def about():
    return render_template("about.html", backtest=DATA.backtest)


@app.route("/refresh", methods=["GET", "POST"])
def refresh():
    ok = request.args.get("ok")
    error = request.args.get("error")
    unlock = request.args.get("unlock")
    if request.method == "POST":
        try:
            download_raw()                                # 1. 下载最新原始数据
            build_dataset(RAW_DIR, CACHE_DIR)             # 2. 重建缓存 JSON
            fetch_live()                                  # 3. 拉实时比分（未配置 key 自动跳过）
            DATA.build()                                  # 4. 重新加载进内存
            return redirect("/refresh?ok=1")
        except Exception as exc:                          # 失败时旧数据不受影响
            app.logger.warning("refresh failed: %s", exc)
            return redirect("/refresh?error=1")
    meta = DATA.dataset.get("meta", {})
    return render_template("refresh.html", meta=meta, ok=ok, error=error,
                           unlock=unlock)


@app.route("/refresh/unlock", methods=["POST"])
def refresh_unlock():
    """输入共享密码解锁实时比分（解密仓库中的 secret.enc，token 只存在内存）。"""
    password = (request.form.get("password") or "").strip()
    if not password:
        return redirect("/refresh?unlock=empty")
    token = decrypt_token(password)
    if not token:
        return redirect("/refresh?unlock=bad")
    cfg.FD_API_TOKEN = token          # 解锁：写入内存，进程结束后自动失效
    try:
        fetch_live()
        DATA.build()
    except Exception as exc:
        app.logger.warning("unlock live fetch failed: %s", exc)
    return redirect("/refresh?unlock=ok")


def _auto_refresh_loop():
    """后台守护线程：每隔 AUTO_REFRESH_HOURS 小时自动下载并重建数据。

    数据源免费版每周更新两次；自动刷新保证网站始终是最新数据，无需手动操作。
    失败（如断网）只记录日志，不影响网站继续用旧数据运行。
    """
    while True:
        time.sleep(AUTO_REFRESH_HOURS * 3600)
        try:
            download_raw()
            build_dataset(RAW_DIR, CACHE_DIR)
            fetch_live()
            DATA.build()
            app.logger.info("auto refresh finished")
        except Exception as exc:
            app.logger.warning("auto refresh failed: %s", exc)


def _live_poll_loop():
    """后台守护线程：每隔 LIVE_POLL_SECONDS 秒拉一次实时比分。

    未配置/未解锁 token 时线程待命（不请求 API）；
    网页输入共享密码解锁后，下一轮即开始拉取。
    免费版限制 10 次请求/分钟；每轮 5 个联赛 = 5 次请求，间隔充足。
    """
    while True:
        if cfg.FD_API_TOKEN:
            try:
                fetch_live()
                DATA.build()
                app.logger.info("live poll updated")
            except Exception as exc:
                app.logger.warning("live poll failed: %s", exc)
        time.sleep(LIVE_POLL_SECONDS)


def _lan_ip():
    """获取本机局域网 IP（供同一 WiFi 下的同学访问）。"""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    if AUTO_REFRESH_HOURS > 0:
        threading.Thread(target=_auto_refresh_loop, daemon=True).start()
        print(f"后台自动刷新已开启：每 {AUTO_REFRESH_HOURS} 小时一次")
    if LIVE_POLL_SECONDS > 0:
        threading.Thread(target=_live_poll_loop, daemon=True).start()
        print("实时比分轮询线程已启动"
              + ("（已解锁）" if cfg.FD_API_TOKEN else "（待命：未配置 token，可在网页输密码解锁）"))

    # 启动方式：python app.py           只允许本机访问（默认，安全）
    #           python app.py lan       局域网模式：同一 WiFi 的同学也能访问
    lan_mode = "lan" in sys.argv
    host = "0.0.0.0" if lan_mode else "127.0.0.1"
    print("=" * 56)
    print("  赛事先知  http://127.0.0.1:5000")
    if lan_mode:
        print(f"  局域网模式已开启：同学访问  http://{_lan_ip()}:5000")
        print("  （需允许 Windows 防火墙；校园网开了 AP 隔离则不行）")
    print("=" * 56)
    app.run(host=host, port=5000, debug=False)
