# -*- coding: utf-8 -*-
"""
handlers 包：把各个路由模块（蓝图）集中导出。
app.py 里的 register_blueprints 通过 `from .handlers import front, admin, ...` 拿到它们。
"""

from .front import front      # 首页、登录、退出、搜索
from .admin import admin      # 管理后台
from .user import user        # 个人用户相关页面
from .job import job          # 职位相关页面
from .company import company  # 企业相关页面
