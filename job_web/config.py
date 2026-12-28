# -*- coding: utf-8 -*-
"""
应用配置：按环境分成三个类，最后用 configs 字典按名字索引。
用法：create_app('development') 会加载 DevelopmentConfig。
"""

import os
from flask_uploads import IMAGES


class BaseConfig(object):
    """公共配置：所有环境都生效。"""
    # 用于签名 session cookie / CSRF token 的密钥，生产环境必须换成随机值并保密
    SECRET_KEY = 'makesure to set a very secret key'
    # 分页大小（每页条数）
    JOB_INDEX_PER_PAGE = 18           # 职位列表页
    COMPANY_INDEX_PER_PAGE = 20       # 企业列表页
    COMPANY_DETAIL_PER_PAGE = 10      # 企业详情页的职位列表
    LIST_PER_PAGE = 15                # 后台/管理页通用


class DevelopmentConfig(BaseConfig):
    """开发环境配置。"""
    DEBUG = True  # 开启调试：报错显示详细堆栈、代码修改自动重载
    # 数据库连接串：mysql+驱动://用户名:密码@主机:端口/库名?字符集
    # 这里连的是 WSL 里的 MySQL（Mirrored 网络模式，Windows 的 127.0.0.1/localhost 可直达）
    SQLALCHEMY_DATABASE_URI = 'mysql+mysqldb://root:1@localhost:3306/job_web?charset=utf8'
    # 关闭 Flask-SQLAlchemy 的修改追踪信号，减少开销（官方推荐设为 False）
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # 上传相关配置（Flask-Reuploaded 读取 UPLOADED_<SET>_ALLOW / UPLOADED_<SET>_DEST）
    UPLOADED_SIZE = 300 * 1024  # 上传文件大小上限：300KB
    UPLOADED_RESUME_ALLOW = IMAGES  # 简历只允许图片
    UPLOADED_RESUME_DEST = os.path.join(os.getcwd(), 'static', 'resume')  # 简历保存目录
    UPLOADED_LOGO_ALLOW = IMAGES    # 企业 LOGO 只允许图片
    UPLOADED_LOGO_DEST = os.path.join(os.getcwd(), 'static', 'logo')      # LOGO 保存目录


class ProductionConfig(BaseConfig):
    """生产环境配置（当前为空，只继承了 BaseConfig）。"""
    pass


class TestingConfig(BaseConfig):
    """测试环境配置（当前为空，只继承了 BaseConfig）。"""
    pass


# 配置名 -> 配置类 的映射，create_app 按名字取
configs = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'testing': TestingConfig
}
