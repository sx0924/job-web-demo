# -*- coding: utf-8 -*-
"""
权限装饰器。

设计：角色用数字大小表示权限高低——
    ROLE_USER    = 10   普通求职者
    ROLE_COMPANY = 20   企业用户
    ROLE_ADMIN   = 30   管理员
数字越大权限越高，所以判断条件可以简化成 current_user.role < role。
"""

from functools import wraps
from flask import abort
from flask_login import current_user
from .models import User


def role_required(role):
    """
    装饰器工厂：返回一个“要求当前用户角色 >= role”的装饰器。

    用法：
        @job.route('/create')
        @company_required      # 等价于 @role_required(User.ROLE_COMPANY)
        def create(): ...
    """
    def decorator(func):
        # @wraps 保留原函数的名字、文档等元信息，方便调试
        @wraps(func)
        def wrapper(*args, **kwargs):
            # 未登录，或者角色等级不够 → 直接返回 404（不暴露“存在但无权限”的信息）
            if not current_user.is_authenticated or current_user.role < role:
                abort(404)
            return func(*args, **kwargs)
        return wrapper
    return decorator


# 两个常用的具体权限装饰器：
company_required = role_required(User.ROLE_COMPANY)  # 企业及以上（企业、管理员）
admin_required = role_required(User.ROLE_ADMIN)      # 仅管理员
