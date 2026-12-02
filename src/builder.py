# -*- coding: utf-8 -*-
"""构建数据集：原始 CSV -> 处理后的 JSON。

“内置示例数据”（data/sample/）与“刷新缓存”（data/cache/）共用同一套逻辑：
    - matches.json   全部历史赛果（三个赛季）
    - fixtures.json  未来赛程（去除已经完赛的场次）
    - meta.json      构建时间、数据量等元信息
    - backtest.json  滚动回测结果（逐场 + 汇总）
"""
import datetime as _dt
from pathlib import Path

from config import SEASONS
from src.backtest import run_backtest
from src.loader import load_raw_fixtures, load_raw_matches, save_json


def build_dataset(raw_dir, out_dir, do_backtest: bool = True) -> dict:
    """从 raw_dir 读取原始 CSV，处理后写入 out_dir。返回 meta 信息。"""
    matches = load_raw_matches(raw_dir)
    fixtures = load_raw_fixtures(raw_dir)

    # 已完赛的场次从“未来赛程”里剔除（数据源更新有时间差）
    finished_ids = {m["id"] for m in matches}
    fixtures = [f for f in fixtures if f["id"] not in finished_ids]

    meta = {
        "built_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "n_matches": len(matches),
        "n_fixtures": len(fixtures),
        "seasons": list(SEASONS),
        "source": "football-data.co.uk",
    }
    out = Path(out_dir)
    save_json(matches, out / "matches.json")
    save_json(fixtures, out / "fixtures.json")
    save_json(meta, out / "meta.json")

    backtest = None
    if do_backtest:
        backtest = run_backtest(matches)
        save_json(backtest, out / "backtest.json")
    return meta
