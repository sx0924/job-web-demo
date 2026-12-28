# -*- coding: utf-8 -*-
"""
应用工厂：把 Flask 实例、各个扩展、各个路由蓝图组装起来。

create_app('development') 会依次做三件事：
    1. 创建 Flask app 并加载配置（configs 字典里按名字取配置类）
    2. 初始化扩展（数据库、迁移、CKEditor、Moment、登录、分享、上传）
    3. 注册蓝图（各路由模块）
"""

import flask
from markupsafe import Markup
from flask import Flask
from job_web.config import configs

# Flask 3 移除了 flask.Markup，旧版 flask-share 仍在从 flask 导入它
# 这里把 Markup 补回 flask 模块上，属于向后兼容补丁
if not hasattr(flask, 'Markup'):
    setattr(flask, 'Markup', Markup)

from job_web.models import db, User, Company
from flask_ckeditor import CKEditor
from flask_migrate import Migrate
from flask_moment import Moment
from flask_login import LoginManager
from flask_share import Share
from flask_uploads import UploadSet, configure_uploads, IMAGES

# 两个上传集合（Flask-Reuploaded 提供）：
#   UploadSet(名称, 允许的扩展名集合)
#   IMAGES 是内置的图片扩展名集合（jpg/png/gif 等）
# 对应的保存目录、允许类型等配置在 config.py 的 UPLOADED_* 选项中
uploaded_resume = UploadSet('resume', IMAGES)
uploaded_logo = UploadSet('logo', IMAGES)


def register_extensions(app):
    """初始化所有 Flask 扩展（把扩展对象和 app 绑定）。"""
    # 数据库：Flask-SQLAlchemy 封装，之后用 db.session / db.Model 操作数据库
    db.init_app(app)
    # 数据库迁移：让 flask db xxx 命令可用，迁移脚本目录默认是 migrations/
    Migrate(app, db)
    # 富文本编辑器 CKEditor：让模板里能用 ckeditor 相关函数
    CKEditor(app)
    # 时间格式化（moment.js）：让模板里能用 moment(...)
    Moment(app)
    # 社交分享按钮
    share = Share()
    share.init_app(app)
    # 登录管理：负责 current_user、login_required 等
    login_manager = LoginManager()
    login_manager.init_app(app)
    # 注册上传配置（读取 app.config 里对应的 UPLOADED_RESUME_* / UPLOADED_LOGO_*）
    configure_uploads(app, uploaded_resume)
    configure_uploads(app, uploaded_logo)
    # 请求体最大大小限制（替代已废弃的 patch_request_class）：
    # 超过这个大小的上传会被 Flask 拦截并触发 413 错误
    app.config['MAX_CONTENT_LENGTH'] = app.config['UPLOADED_SIZE']
    # 下面又初始化了一次 LoginManager（原代码重复），会覆盖上面那个
    login_manager = LoginManager()
    login_manager.init_app(app)

    @login_manager.user_loader
    def user_loader(id):
        """
        Flask-Login 用 session 中保存的 id 找当前登录用户。
        本项目的用户体系里 User 和 Company 是两张表、共用登录：
        先查个人用户表，查不到再查企业表。
        因为 User.id 从 100000000 起、Company.id 从 1 起，两张表 id 不会冲突。
        """
        if User.query.get(id):
            return User.query.get(id)
        elif Company.query.get(id):
            return Company.query.get(id)

    # 未登录访问需要登录的页面时，跳转到该蓝图/端点对应的登录页
    login_manager.login_view = 'front.login'


def register_blueprints(app):
    """注册所有路由蓝图（每个蓝图对应 handlers/ 下的一个模块）。"""
    from .handlers import front, admin, user, company, job
    app.register_blueprint(front)    # 首页、登录、退出、搜索（无前缀）
    app.register_blueprint(user)     # /user/...
    app.register_blueprint(admin)    # /admin/...
    app.register_blueprint(company)  # /company/...
    app.register_blueprint(job)      # /job/...


def create_app(config):
    """应用工厂函数：给定配置名（development/production/testing），返回配置好的 Flask app。"""
    app = Flask(__name__)
    # 从配置类加载全部大写属性到 app.config（如 SECRET_KEY、SQLALCHEMY_DATABASE_URI）
    app.config.from_object(configs.get(config))
    register_extensions(app)
    register_blueprints(app)
    return app
