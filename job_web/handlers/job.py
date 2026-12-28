# -*- coding: utf-8 -*-
"""
job 蓝图：职位相关页面，URL 前缀 /job。

路由列表（公开）：
    GET      /job/                职位列表（分页 + 关键字搜索）
    GET      /job/<id>            职位详情

路由列表（求求职者，需要登录 @login_required）：
    GET/POST /job/<id>/apply      投递该职位

路由列表（企业 / 管理员，@company_required）：
    GET/POST /job/create          新建职位
    GET/POST /job/<id>/edit       编辑职位
    GET/POST /job/<id>/delete     删除职位
    GET      /job/<id>/disable    职位下线
    GET      /job/<id>/enable     职位上线

辅助函数：
    redirect_job_index()          按当前角色跳转到对应“职位列表”页
"""

from flask import Blueprint, render_template, abort,\
    current_app, redirect, url_for, flash, request
from flask_login import current_user, login_required
from ..decorators import company_required
from ..models import Job, db, Delivery
from ..forms import EXP, JobForm

job = Blueprint('job', __name__, url_prefix='/job')


@job.route('/')
def index():
    """职位列表：只显示上线中的职位，支持按职位名模糊搜索，按创建时间倒序分页。"""
    page = request.args.get('page', default=1, type=int)
    kw = request.args.get('kw')
    flt = {Job.is_enable is True}
    if kw is not None and kw != '':
        flt.update({Job.name.like('%{}%'.format(kw))})
    pagination = Job.query.filter(*flt).order_by(
            Job.created_at.desc()).paginate(
                page=page,
                per_page=current_app.config['JOB_INDEX_PER_PAGE'],
                error_out=False
            )
    # filter=EXP 传给模板，用来渲染工作年限筛选选项（注意这里用的是 Python 的 EXP 列表）
    return render_template('job/index.html', pagination=pagination,
                           kw=kw, filter=EXP, active='job')


@job.route('/<int:job_id>')
def detail(job_id):
    """职位详情页。已下线的职位只有所属企业自己能看到。"""
    job_obj = Job.query.get_or_404(job_id)
    # 职位下线且当前用户不是该职位所属公司 → 404
    if not job_obj.is_enable and job_obj.company_id != current_user.id:
        abort(404)
    return render_template('job/detail.html', job=job_obj)


@job.route('/<int:job_id>/apply', methods=['GET', 'POST'])
@login_required
def apply(job_id):
    """求职者投递职位：要求已登录、是求职者身份、已上传简历。"""
    job_obj = Job.query.get_or_404(job_id)
    if not current_user.is_user():
        abort(404)  # 企业/管理员不能投递
    if not current_user.resume:
        flash('请先上传简历', 'warning')
        return redirect(url_for('user.resume'))
    elif job_obj.is_applied():
        flash('已经投递过该职位', 'warning')
        return redirect(url_for('job.detail', job_id=job_id))
    # 创建一条投递记录：记录职位、求职者、企业、以及当时的简历地址快照
    delivery = Delivery(
        job_id=job_id,
        user_id=current_user.id,
        company_id=job_obj.company.id,
        resume=current_user.resume
    )
    db.session.add(delivery)
    db.session.commit()
    flash('简历投递成功', 'success')
    return redirect(url_for('job.detail', job_id=job_id))


@job.route('/create', methods=['GET', 'POST'])
@company_required
def create():
    """企业新建职位。"""
    form = JobForm()
    if form.validate_on_submit():
        company_id = current_user.id  # 企业的 id 就是 Company 表的主键
        form.create_job(company_id)
        flash('职位创建成功', 'success')
        return redirect_job_index()
    return render_template('job/create.html', form=form, active='manage', panel='create')


@job.route('/<int:job_id>/edit', methods=['GET', 'POST'])
@company_required
def edit(job_id):
    """编辑职位：只有职位所属企业本人、或管理员可以编辑。"""
    job_obj = Job.query.get_or_404(job_id)
    if job_obj.company_id != current_user.id and not current_user.is_admin():
        abort(404)
    form = JobForm(obj=job_obj)  # 用已有职位数据填充表单
    if form.validate_on_submit():
        form.update_job(job_obj)
        flash('职位更新成功', 'success')
        return redirect_job_index()
    return render_template('job/edit.html', form=form, job_id=job_id)


@job.route('/<int:job_id>/delete', methods=['GET', 'POST'])
@company_required
def delete(job_id):
    """删除职位：同样校验归属（企业本人或管理员）。"""
    job_obj = Job.query.get_or_404(job_id)
    if job_obj.company_id != current_user.id and not current_user.is_admin():
        abort(404)
    db.session.delete(job_obj)
    db.session.commit()
    flash('职位删除成功', 'success')
    return redirect_job_index()


@job.route('<int:job_id>/disable')
@company_required
def disable(job_id):
    """职位下线：把 is_enable 设为 False，对外不可见（仍保留在企业管理列表里）。"""
    job_obj = Job.query.get_or_404(job_id)
    if not current_user.is_admin() and current_user.id != job_obj.company.id:
        abort(404)
    if not job_obj.is_enable:
        flash('职位已下线', 'warning')  # 已经是下线状态，只提示不重复改
    else:
        job_obj.is_enable = False
        db.session.add(job_obj)
        db.session.commit()
        flash('职位下线成功', 'success')
    return redirect_job_index()


@job.route('<int:job_id>/enable')
@company_required
def enable(job_id):
    """职位上线：把 is_enable 设为 True。"""
    job_obj = Job.query.get_or_404(job_id)
    if not current_user.is_admin() and current_user.id != job_obj.company.id:
        abort(404)
    if job_obj.is_enable:
        flash('职位已上线', 'warning')
    else:
        job_obj.is_enable = True
        db.session.add(job_obj)
        db.session.commit()
        flash('职位上线成功', 'success')
    return redirect_job_index()


def redirect_job_index():
    """操作完成后按当前登录角色跳到对应的职位管理/首页。"""
    if current_user.is_admin():
        return redirect(url_for('admin.job'))
    elif current_user.is_company():
        return redirect(url_for('company.jobs'))
    else:
        return redirect(url_for('front.index'))
