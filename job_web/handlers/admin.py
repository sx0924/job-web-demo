# -*- coding: utf-8 -*-
"""
admin 蓝图：管理后台，URL 前缀 /admin。
所有路由都加了 @admin_required，只有角色为 ROLE_ADMIN(30) 的用户能访问，
其他人访问会得到 404。

路由列表：
    GET /admin/          后台首页
    GET /admin/user      用户列表（分页）
    GET /admin/company   企业列表（分页）
    GET /admin/job       职位列表（分页）
"""

from flask import Blueprint, render_template, \
    current_app, redirect, url_for, flash, request
from flask_login import login_user
from ..models import User, Job, Company
from ..decorators import admin_required

admin = Blueprint('admin', __name__, url_prefix='/admin')


@admin.route('/')
@admin_required
def index():
    """管理后台首页。"""
    return render_template('admin/index.html')


@admin.route('/user')
@admin_required
def user():
    """用户列表：第 page 页，每页 LIST_PER_PAGE 条。"""
    page = request.args.get('page', default=1, type=int)
    # paginate 返回 Pagination 对象：包含当前页记录、总页数、上一页/下一页等
    # error_out=False：页码超范围时不报 404，而是返回空页
    pagination = User.query.paginate(
        page=page,
        per_page=current_app.config['LIST_PER_PAGE'],
        error_out=False
    )
    return render_template('admin/user.html', pagination=pagination)


@admin.route('/company')
@admin_required
def company():
    """企业列表（分页）。"""
    page = request.args.get('page', default=1, type=int)
    pagination = Company.query.paginate(
        page=page,
        per_page=current_app.config['LIST_PER_PAGE'],
        error_out=False
    )
    return render_template('admin/company.html', pagination=pagination)


@admin.route('/job')
@admin_required
def job():
    """职位列表（分页）。"""
    page = request.args.get('page', default=1, type=int)
    pagination = Job.query.paginate(
        page=page,
        per_page=current_app.config['LIST_PER_PAGE'],
        error_out=False
    )
    return render_template('admin/job.html', pagination=pagination)


# @admin.route('/resume')
# @admin_required
# def resume():
#     page = request.args.get('page', default=1, type=int)
#     content = User.query.paginate(
#         page=page,
#         per_page=current_app.config['LIST_PER_PAGE'],
#         error_out=False
#     )
#     return render_template('admin/resumes.html', content=content)
# 上面是原作者注释掉的路由，功能未完成（对应的 admin/resumes.html 也没有）
