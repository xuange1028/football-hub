# -*- coding: utf-8 -*-
"""球队英文名 -> 中文名映射（覆盖 24/25 ~ 26/27 三个赛季五大联赛出现过的球队）。

未收录的球队名会原样显示英文，不影响运行。
"""
TEAM_NAMES = {
    # ===== 英超 =====
    "Arsenal": "阿森纳", "Aston Villa": "阿斯顿维拉", "Bournemouth": "伯恩茅斯",
    "Brentford": "布伦特福德", "Brighton": "布莱顿", "Chelsea": "切尔西",
    "Coventry": "考文垂", "Crystal Palace": "水晶宫", "Everton": "埃弗顿",
    "Fulham": "富勒姆", "Hull": "赫尔城", "Ipswich": "伊普斯维奇",
    "Leeds": "利兹联", "Liverpool": "利物浦", "Man City": "曼城",
    "Man United": "曼联", "Newcastle": "纽卡斯尔联", "Nott'm Forest": "诺丁汉森林",
    "Sunderland": "桑德兰", "Tottenham": "热刺", "Leicester": "莱斯特城",
    "Southampton": "南安普顿", "West Ham": "西汉姆联", "Wolves": "狼队",
    "Burnley": "伯恩利",
    # ===== 德甲 =====
    "Augsburg": "奥格斯堡", "Bayern Munich": "拜仁慕尼黑", "Dortmund": "多特蒙德",
    "Ein Frankfurt": "法兰克福", "Elversberg": "埃尔弗斯贝格", "FC Koln": "科隆",
    "Freiburg": "弗赖堡", "Hamburg": "汉堡", "Hoffenheim": "霍芬海姆",
    "Leverkusen": "勒沃库森", "M'gladbach": "门兴格拉德巴赫", "Mainz": "美因茨",
    "Paderborn": "帕德博恩", "RB Leipzig": "莱比锡红牛", "Schalke 04": "沙尔克04",
    "Stuttgart": "斯图加特", "Union Berlin": "柏林联合", "Werder Bremen": "云达不来梅",
    "Bochum": "波鸿", "Heidenheim": "海登海姆", "Holstein Kiel": "基尔",
    "St Pauli": "圣保利", "Wolfsburg": "沃尔夫斯堡",
    # ===== 西甲 =====
    "Alaves": "阿拉维斯", "Ath Bilbao": "毕尔巴鄂竞技", "Ath Madrid": "马德里竞技",
    "Barcelona": "巴塞罗那", "Betis": "皇家贝蒂斯", "Celta": "塞尔塔",
    "Elche": "埃尔切", "Espanol": "西班牙人", "Getafe": "赫塔费",
    "La Coruna": "拉科鲁尼亚", "Levante": "莱万特", "Malaga": "马拉加",
    "Osasuna": "奥萨苏纳", "Real Madrid": "皇家马德里", "Santander": "桑坦德竞技",
    "Sevilla": "塞维利亚", "Sociedad": "皇家社会", "Valencia": "瓦伦西亚",
    "Vallecano": "巴列卡诺", "Villarreal": "比利亚雷亚尔", "Girona": "赫罗纳",
    "Las Palmas": "拉斯帕尔马斯", "Leganes": "莱加内斯", "Mallorca": "马略卡",
    "Valladolid": "巴拉多利德", "Oviedo": "奥维耶多",
    # ===== 意甲 =====
    "Atalanta": "亚特兰大", "Bologna": "博洛尼亚", "Cagliari": "卡利亚里",
    "Como": "科莫", "Fiorentina": "佛罗伦萨", "Frosinone": "弗罗西诺内",
    "Genoa": "热那亚", "Inter": "国际米兰", "Juventus": "尤文图斯",
    "Lazio": "拉齐奥", "Lecce": "莱切", "Milan": "AC米兰",
    "Monza": "蒙扎", "Napoli": "那不勒斯", "Parma": "帕尔马",
    "Roma": "罗马", "Sassuolo": "萨索洛", "Torino": "都灵",
    "Udinese": "乌迪内斯", "Venezia": "威尼斯", "Empoli": "恩波利",
    "Verona": "维罗纳", "Cremonese": "克雷莫内塞", "Pisa": "比萨",
    # ===== 法甲 =====
    "Angers": "昂热", "Auxerre": "欧塞尔", "Brest": "布雷斯特",
    "Le Havre": "勒阿弗尔", "Le Mans": "勒芒", "Lens": "朗斯",
    "Lille": "里尔", "Lorient": "洛里昂", "Lyon": "里昂",
    "Marseille": "马赛", "Monaco": "摩纳哥", "Nice": "尼斯",
    "Paris FC": "巴黎FC", "Paris SG": "巴黎圣日耳曼", "Rennes": "雷恩",
    "Strasbourg": "斯特拉斯堡", "Toulouse": "图卢兹", "Troyes": "特鲁瓦",
    "Montpellier": "蒙彼利埃", "Nantes": "南特", "Reims": "兰斯",
    "St Etienne": "圣埃蒂安", "Metz": "梅斯",
}


def cn(team: str) -> str:
    """英文队名转中文，找不到时返回原名。"""
    return TEAM_NAMES.get(team, team)
