# -*- coding: utf-8 -*-
"""
company 蓝图：企业相关页面，URL 前缀 /company。

路由列表（公开）：
    GET/POST /company/register        企业注册
    GET      /company/                企业列表（分页 + 关键字搜索）
    GET      /company/<id>            企业详情（?job=1 查看在招职位）

路由列表（需要企业权限 @company_required）：
    GET/POST /company/account         编辑企业资料 / 上传 LOGO
    GET      /company/jobs            本企业的职位管理列表
    GET      /company/resumes         收到的投递列表（按状态筛选）
    GET      /company/resume/accept   把投递标记为“列入面试”
    GET      /company/resume/reject   把投递标记为“不合适”
    errorhandler(413)                 上传过大处理
"""

from flask import Blueprint, render_template, \
    redirect, url_for, flash, request, current_app, abort
from flask_login import current_user
from ..decorators import company_required
from ..forms import RegisterCompanyForm, CompanyDetailForm
from ..models import Company, Job, Delivery, db

company = Blueprint('company', __name__, url_prefix='/company')


@company.route('/register', methods=['GET', 'POST'])
def register():
    """企业注册（已登录用户不允许再注册）。"""
    if current_user.is_authenticated:
        return redirect(url_for('front.index'))
    form = RegisterCompanyForm()
    if form.validate_on_submit():
        form.create_company()
        flash('注册成功，请登录', 'success')
        return redirect(url_for('front.login'))
    return render_template('company/register.html', form=form, active='company_register')


@company.route('/')
def index():
    """企业列表：只显示启用的企业，支持按名称模糊搜索，按更新时间倒序分页。"""
    page = request.args.get('page', default=1, type=int)
    kw = request.args.get('kw')  # 搜索关键词（来自 /search 跳转）
    # 过滤条件（原代码用集合写法，实际传入 filter(*flt) 时布尔 True 也会被当作条件）
    flt = {Company.is_enable is True}
    if kw is not None and kw != '':
        # ilike 是不区分大小写的模糊匹配，%kw% 表示包含关键字
        flt.update({Company.name.ilike('%{}%'.format(kw))})
    pagination = Company.query.filter(*flt).order_by(Company.updated_at.desc()).paginate(
        page=page, per_page=current_app.config['COMPANY_INDEX_PER_PAGE'], error_out=False)
    # pagination 对象：模板里用它渲染分页控件和当前页的数据列表
    return render_template('company/index.html', pagination=pagination, kw=kw, active='company')


@company.route('/<int:company_id>')
def detail(company_id):
    """企业详情页：默认显示公司信息（panel=about），带 ?job=1 时显示在招职位分页。"""
    # get_or_404：按主键查，查不到直接返回 404 页面
    company_obj = Company.query.get_or_404(company_id)
    if not company_obj.is_enable:
        abort(404)  # 被禁用的企业对外不可见
    if request.args.get('job'):
        # 查看该企业的在招职位
        page = request.args.get('page', default=1, type=int)
        pagination = company_obj.enabled_jobs().order_by(Job.updated_at.desc()).paginate(
            page=page, per_page=current_app.config['COMPANY_DETAIL_PER_PAGE'], error_out=False)
        return render_template('company/detail.html', pagination=pagination, panel='jobs', company=company_obj)
    return render_template('company/detail.html', company=company_obj, panel='about', active='detail')


@company.route('/account', methods=['GET', 'POST'])
@company_required
def edit():
    """企业编辑资料。current_user 此时是企业对象（Company 实例）。"""
    form = CompanyDetailForm(obj=current_user)
    logo_url = current_user.logo
    if form.validate_on_submit():
        logo_url = form.update_detail(current_user)
        print(logo_url)  # 调试用输出（可删）
        flash('企业信息更新成功', 'success')
    return render_template('company/edit.html', form=form, file_url=logo_url, panel='edit', active='manage')


@company.route('/jobs')
@company_required
def jobs():
    """企业自己的职位列表（包含已下线的职位），按更新时间倒序分页。"""
    page = request.args.get('page', default=1, type=int)
    pagination = current_user.jobs.order_by(Job.updated_at.desc()).paginate(
        page=page, per_page=current_app.config['LIST_PER_PAGE'], error_out=False)
    return render_template('company/jobs.html', pagination=pagination, active='manage', panel='jobs')


@company.route('/resumes')
@company_required
def resumes():
    """企业收到的投递（简历）列表，可按状态筛选（默认 status=1 等待处理）。"""
    status = request.args.get('status', '1')
    page = request.args.get('page', default=1, type=int)
    pagination = current_user.delivery.filter_by(status=status).order_by(Delivery.updated_at.desc()).paginate(
        page=page, per_page=current_app.config['LIST_PER_PAGE'], error_out=False)
    return render_template('company/resumes.html', pagination=pagination,
                           active='manage', panel='resumes', status=status)


@company.route('/resume/accept')
@company_required
def resume_accept():
    """企业把某条投递标记为“已列入面试”。（原代码用 GET 请求修改状态）"""
    delivery_id = request.args.get('delivery_id')
    # 只允许操作投递到自己企业的记录：current_user.delivery 关联的是该企业的投递
    delivery = current_user.delivery.filter_by(id=delivery_id).first_or_404()
    delivery.accept()               # 修改内存对象的状态
    db.session.add(delivery)        # 标记为待保存
    db.session.commit()             # 提交到数据库
    flash('已列入面试', 'success')
    return redirect(url_for('company.resumes'))


@company.route('/resume/reject')
@company_required
def resume_reject():
    """企业把某条投递标记为“不合适”。（同样用 GET 请求）"""
    delivery_id = request.args.get('delivery_id')
    delivery = current_user.delivery.filter_by(id=delivery_id).first_or_404()
    delivery.reject()
    db.session.add(delivery)
    db.session.commit()
    flash('已列入不合适', 'warning')
    return redirect(url_for('company.resumes'))


@company.errorhandler(413)
def page_not_found(error):
    """413 = 上传文件超过大小限制（MAX_CONTENT_LENGTH），提示后返回当前页面。"""
    flash('图片大小超过限制', 'warning')
    return redirect(request.path)
