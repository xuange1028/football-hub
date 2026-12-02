# -*- coding: utf-8 -*-
"""数据刷新：从 football-data.co.uk 重新下载原始数据（免费、无需 API key）。

网站页面只读处理后的 JSON；只有点“刷新数据”时才访问网络下载。
下载失败会抛异常，由调用方（app 的刷新接口）捕获并提示，旧数据不受影响。
"""
import time
import urllib.request

from config import LEAGUES, RAW_DIR, SEASONS

SEASON_CSV = "https://football-data.co.uk/mmz4281/{season}/{code}.csv"
FIXTURES_URL = "https://football-data.co.uk/fixtures.csv"


def _download(url, dest, timeout=60, retries=3):
    """下载单个文件；网络抖动时自动重试（最多 retries 次）。"""
    last_exc = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0 (course-project; educational use)"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            return
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))   # 2s、4s 后重试
    raise last_exc


def download_raw() -> int:
    """下载 15 个赛季 CSV + fixtures.csv，返回下载文件数。"""
    n = 0
    for season in SEASONS:
        for code in LEAGUES:
            _download(SEASON_CSV.format(season=season, code=code),
                      RAW_DIR / f"{season}-{code}.csv")
            n += 1
    _download(FIXTURES_URL, RAW_DIR / "fixtures.csv")
    return n + 1
