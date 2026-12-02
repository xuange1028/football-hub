# -*- coding: utf-8 -*-
"""全局配置：五大联赛、目录路径、可选 API Token。"""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "data" / "raw"        # 原始 CSV 下载目录
SAMPLE_DIR = BASE_DIR / "data" / "sample"  # 内置示例数据（随仓库提交，离线可用）
CACHE_DIR = BASE_DIR / "data" / "cache"    # 运行时“刷新数据”生成的最新数据

# football-data.co.uk 的赛季代号：26/27、25/26、24/25（用于历史数据和 Elo 训练）
SEASONS = ("2627", "2526", "2425")

# 五大联赛配置：CSV 代号 -> 中文名/国家/联赛标志图
LEAGUES = {
    "E0":  {"name": "英超", "country": "英格兰", "emblem": "https://crests.football-data.org/PL.png"},
    "D1":  {"name": "德甲", "country": "德国",   "emblem": "https://crests.football-data.org/BL1.png"},
    "SP1": {"name": "西甲", "country": "西班牙", "emblem": "https://crests.football-data.org/PD.png"},
    "I1":  {"name": "意甲", "country": "意大利", "emblem": "https://crests.football-data.org/SA.png"},
    "F1":  {"name": "法甲", "country": "法国",   "emblem": "https://crests.football-data.org/FL1.png"},
}

# 可选：DeepSeek 大模型 API Key（用于“AI 深度分析”文案）。
# 留空时页面自动使用内置模板文案，不影响任何功能。
LLM_API_KEY = ""
LLM_BASE_URL = "https://api.deepseek.com/chat/completions"
LLM_MODEL = "deepseek-chat"
LLM_TIMEOUT = 20  # 秒

# football-data.org 实时 API Token（用于比赛 LIVE 直播比分，可选）。
# 留空时网站使用 football-data.co.uk 免费数据，功能不受影响。
FD_API_TOKEN = ""
FD_API_BASE = "https://api.football-data.org/v4"
LIVE_POLL_SECONDS = 300   # 网站运行时每隔多久拉一次实时比分（秒）；0 表示关闭轮询
                         # 免费版限制 10 次请求/分钟；每轮 5 个联赛 = 5 次请求，300 秒一轮非常安全

# 看球入口：咪咕视频体育频道（官方站，进入后选“体育/足球”找对应场次）
WATCH_LINK = "https://www.miguvideo.com/"

# 后台自动刷新数据的时间间隔（小时）；0 表示关闭自动刷新
# 注意：免费数据源每周三/周日更新，自动刷新保证“数据源一更新，网站就跟上”
AUTO_REFRESH_HOURS = 6

# 本地密钥覆盖（secret.py 已被 gitignore，提交仓库时不会带上）
try:
    from secret import FD_API_TOKEN as _T, LLM_API_KEY as _K  # noqa: F401
    FD_API_TOKEN = _T
    LLM_API_KEY = _K
except ImportError:
    pass

# 模型参数
ELO_INIT = 1500.0      # Elo 初始分
ELO_HOME_ADV = 65.0    # 主场优势（Elo 分）
ELO_K = 30.0           # Elo 更新系数
ELO_BLEND = 0.5        # Elo 对泊松期望进球 λ 的修正强度
DC_RHO = -0.10         # Dixon-Coles 低比分修正系数
MAX_GOALS = 8          # 比分概率矩阵最大比分（8 球以上合并）
