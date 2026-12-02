# -*- coding: utf-8 -*-
"""数据加载模块测试：CSV 解析、id 生成、时区换算。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.loader import (beijing_kickoff, make_id, parse_uk_date, slug,
                        sort_key)


def test_parse_uk_date():
    assert parse_uk_date("21/08/2026") == "2026-08-21"
    assert parse_uk_date("05/09/2026") == "2026-09-05"


def test_slug():
    assert slug("Nott'm Forest") == "Nottm-Forest"
    assert slug("Man United") == "Man-United"


def test_make_id():
    mid = make_id("E0", "2026-08-21", "Arsenal", "Coventry")
    assert mid == "E0-2026-08-21-Arsenal-Coventry"


def test_beijing_kickoff_winter():
    """冬季（英国 UTC+0）北京时间 = 英国时间 +8。"""
    m = {"date": "2026-11-29", "time": "16:30"}
    assert beijing_kickoff(m) == "11-30 00:30"


def test_beijing_kickoff_summer():
    """夏季（英国夏令时 UTC+1）北京时间 = 英国时间 +7。"""
    m = {"date": "2026-08-21", "time": "20:00"}
    assert beijing_kickoff(m) == "08-22 03:00"


def test_sort_key_orders_by_date_then_time():
    a = {"id": "x-a", "date": "2026-11-29", "time": "12:00"}
    b = {"id": "x-b", "date": "2026-11-29", "time": "16:30"}
    c = {"id": "x-c", "date": "2026-11-30", "time": "12:00"}
    assert sort_key(a) < sort_key(b) < sort_key(c)
