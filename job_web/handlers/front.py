# -*- coding: utf-8 -*-
"""
front 蓝图：前台公共页面（没有 URL 前缀）。

路由列表：
    GET  /           首页
    GET/POST /login  登录（个人和企业共用）
    GET/POST /logout 退出登录（需要登录）
    GET  /search     搜索入口（根据 type 跳转到职位或企业列表）
"""

from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from ..models import Job, User, Company, db
from ..forms import LoginForm

# Blueprint(名称, 模块名)：名称会在 url_for('front.login') 这类调用里使用
front = Blueprint('front', __name__)


@front.route('/')
def index():
    """首页：展示最多 8 家有在招职位的企业 + 12 条最新职位。"""
    # 所有已启用的企业，按更新时间倒序
    company_all = Company.query.filter(Company.is_enable.is_(True)).order_by(Company.updated_at.desc())
    companies = []
    # 逐个遍历（原代码写法），只保留有在招职位的企业，凑够 8 家就停
    for c in company_all:
        if c and c.enabled_jobs().count() != 0:
            companies.append(c)
            if len(companies) == 8:
                break
    # 每个公司取最新的一条职位，再取最近更新的 12 条（兼容 MySQL 8 only_full_group_by）
    # row_number() over (partition by company_id order by updated_at desc)：
    # 给每个公司的职位按更新时间倒序编号，rn=1 就是该公司最新的职位
    ranked_jobs = db.session.query(
        Job.id.label('job_id'),
        db.func.row_number().over(
            partition_by=Job.company_id,
            order_by=Job.updated_at.desc()
        ).label('rn')
    ).subquery()
    # 再和 job 表 join 回来，只取每个公司最新的那条（rn == 1），最终最多 12 条
    jobs = Job.query.join(ranked_jobs, Job.id == ranked_jobs.c.job_id).filter(
        ranked_jobs.c.rn == 1
    ).order_by(Job.updated_at.desc()).limit(12)
    return render_template('index.html', active='index', jobs=jobs, companies=companies)


@front.route('/login', methods=['GET', 'POST'])
def login():
    """登录：先在 user 表按邮箱找，找不到再在 company 表按邮箱找。"""
    if current_user.is_authenticated:
        # 已登录用户直接回首页
        return redirect(url_for('front.index'))
    form = LoginForm()
    # validate_on_submit()：POST 请求且所有校验通过时为 True
    if form.validate_on_submit():
        # 先查求职者表
        user_data = User.query.filter_by(email=form.email.data).first()
        if not user_data:
            # 再查企业表（两张表共用一套登录）
            user_data = Company.query.filter_by(email=form.email.data).first()
            if not user_data:
                flash('登录信息有误，请重新登录', 'danger')
                return redirect(url_for('front.login'))
        # 校验密码（比对哈希）
        if not user_data.check_password(form.password.data):
            flash('登录信息有误，请重新登录', 'danger')
            return redirect(url_for('front.login'))
        # 被管理员禁用的账号不能登录
        if not user_data.is_enable:
            flash('该用户不可用，请联系网站管理员', 'danger')
            return redirect(url_for('front.login'))
        # 登录成功：把用户 id 写入 session；remember_me 决定是否长期记住
        login_user(user_data, form.remember_me.data)
        flash('登录成功', 'success')
        # ?next=xxx 参数：登录后跳回原本要访问的页面
        next_page = request.args.get('next')
        return redirect(next_page or url_for('front.index'))
    # GET 请求或校验失败：重新渲染登录页（失败时 form 会带上错误信息）
    return render_template('login.html', form=form, active='login')


@front.route('/logout', methods=['GET', 'POST'])
@login_required  # 必须登录才能访问
def logout():
    """退出登录：清掉 session 里的登录信息。"""
    logout_user()
    flash('您已经退出登录', 'success')
    return redirect(url_for('front.index'))


@front.route('/search')
def search():
    """搜索入口：根据 type 参数把关键字转发给职位列表或企业列表页。"""
    search_type = request.args.get('type')  # 'job' 或 'company'
    kw = request.args.get('kw')             # 搜索关键字
    if search_type == 'job':
        return redirect(url_for('job.index', kw=kw))
    elif search_type == 'company':
        return redirect(url_for('company.index', kw=kw))
    else:
        return redirect(url_for('front.index'))
