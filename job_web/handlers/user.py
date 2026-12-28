# -*- coding: utf-8 -*-
"""
user 蓝图：个人求职者相关页面，URL 前缀 /user。

路由列表：
    GET/POST /user/register  注册
    GET/POST /user/account   编辑个人资料（登录，仅求职者）
    GET/POST /user/resume    上传简历（登录，仅求职者）
    GET      /user/delivery  我的投递记录（登录，仅求职者）
    errorhandler(413)        上传文件过大时的处理
"""

from flask import Blueprint, render_template, flash, redirect, url_for, request, current_app
from flask_login import current_user, login_required
from ..forms import UserDetailForm, RegisterUserForm, UserResumeForm
from ..models import Delivery

user = Blueprint('user', __name__, url_prefix='/user')


@user.route('/register', methods=['GET', 'POST'])
def register():
    """个人用户注册。"""
    if current_user.is_authenticated:
        return redirect(url_for('front.index'))
    form = RegisterUserForm()
    if form.validate_on_submit():
        form.create_user()  # 写入 user 表
        flash('注册成功，请登录', 'success')
        return redirect(url_for('front.login'))
    return render_template('user/register.html', form=form, active='user_register')


@user.route('/account', methods=['GET', 'POST'])
@login_required
def edit():
    """编辑个人资料。企业账号访问会被重定向回首页。"""
    if not current_user.is_user():  # 只有求职者能用
        return redirect(url_for("front.index"))
    # obj=current_user：把当前用户已有数据填充到表单里作为初始值
    form = UserDetailForm(obj=current_user)
    if form.validate_on_submit():
        form.update_detail(current_user)
        flash('个人信息更新成功', 'success')
        return redirect(url_for('user.edit'))
    return render_template('user/edit.html', form=form, active='manage', panel='edit')


@user.route('/resume', methods=['GET', 'POST'])
@login_required
def resume():
    """上传/更换简历图片。"""
    if not current_user.is_user():
        return redirect(url_for("front.index"))
    form = UserResumeForm()
    resume_url = current_user.resume  # 已上传过的简历地址，用于页面展示
    if form.validate_on_submit():
        resume_url = form.upload_resume(current_user)
    return render_template('user/resume.html', form=form, file_url=resume_url, active='manage', panel='resume')


@user.route('/delivery')
@login_required
def delivery():
    """我的投递记录列表，可按 status 状态筛选，分页显示。"""
    if not current_user.is_user():
        return redirect(url_for("front.index"))
    # status 来自查询参数：1 等待中 / 2 不合适 / 3 已列入面试；不传则看全部
    status = request.args.get('status', None)
    page = request.args.get('page', default=1, type=int)  # 页码，默认第 1 页
    # current_user.delivery 是通过 Delivery.user 关系的 backref 拿到的查询对象
    if status:
        pagination = current_user.delivery.filter_by(status=status).order_by(Delivery.updated_at.desc()).paginate(
            page=page, per_page=current_app.config['LIST_PER_PAGE'], error_out=False)
    else:
        pagination = current_user.delivery.order_by(Delivery.updated_at.desc()).paginate(
            page=page, per_page=current_app.config['LIST_PER_PAGE'], error_out=False)
    return render_template('user/delivery.html', pagination=pagination,
                           active='manage', panel='delivery', status=status)


@user.errorhandler(413)
def page_not_found(error):
    """413 = 请求体过大：上传文件超过 MAX_CONTENT_LENGTH 时触发，提示后返回原页面。"""
    flash('文件大小超过限制', 'warning')
    return redirect(request.path)
