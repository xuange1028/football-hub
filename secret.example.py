# -*- coding: utf-8 -*-
"""启用“实时比分”的模板文件（本文件会随仓库提交，不含任何真实密钥）。

使用方法（任选其一）：
1. 自己注册免费 API：https://www.football-data.org/client/register
   （注册后登录 Account 页面复制 X-Auth-Token）；
2. 使用同学分享的 Token（私下分享，不要提交到 GitHub）。

然后把本文件复制为 secret.py（同一目录），填入 Token：
    FD_API_TOKEN = "粘贴你的Token到这里"

不配置也不影响任何功能：网站自动使用内置示例数据与免费 CSV 数据源。
"""
FD_API_TOKEN = ""
LLM_API_KEY = ""   # 可选：DeepSeek API key，用于“AI 深度分析”文案
