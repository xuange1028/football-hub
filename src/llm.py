# -*- coding: utf-8 -*-
"""可选的大模型（DeepSeek）AI 分析接入。

- config.LLM_API_KEY 为空时，generate_analysis() 直接返回 None，页面自动使用模板文案；
- 调用失败（无网络/超时等）同样返回 None，绝不拖垮页面其他功能。
"""
import json
import urllib.request

from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_TIMEOUT

SYSTEM_PROMPT = (
    "你是一名足球数据分析师。请基于用户提供的真实数据（近期战绩、交锋记录、"
    "模型预测概率），用简体中文写一段 300 字左右的赛前分析：先讲双方近期状态，"
    "再讲历史交锋，然后解读预测数据，最后给出观点（看好哪一方、可能的比分）。"
    "语言像懂球帝/虎扑的赛前前瞻，不要编造数据中没有的信息。"
)


def generate_analysis(prompt: str, system: str = SYSTEM_PROMPT):
    """调用 DeepSeek 生成分析文本；失败或未配置 key 时返回 None。"""
    if not LLM_API_KEY:
        return None
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
        "max_tokens": 800,
    }
    req = urllib.request.Request(
        LLM_BASE_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {LLM_API_KEY}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=LLM_TIMEOUT) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
