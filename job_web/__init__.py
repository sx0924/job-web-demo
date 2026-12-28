# -*- coding: utf-8 -*-
"""
job_web 包：招聘网站应用。

包的目录结构：
    app.py          应用工厂 create_app()：创建 Flask 实例、初始化扩展、注册蓝图
    config.py       配置类（开发/生产/测试）
    models.py       数据库模型：User / Company / Job / Delivery（以及表结构定义）
    forms.py        WTForms 表单：注册、登录、资料编辑、简历上传、职位发布等
    decorators.py   权限装饰器：如 company_required / admin_required
    handlers/       路由蓝图（按角色/功能划分）：
                      front   首页、登录、退出、搜索
                      user    个人用户注册、信息、简历、投递记录
                      company 企业注册、列表、详情、管理（职位/简历反馈）
                      job     职位列表、详情、投递、企业职位增删改上下线
                      admin   管理后台（用户、企业、职位列表）
"""

# 原作者信息（仅元数据，无功能作用）
__author__ = 'zkqiang'
__github__ = 'https://github.com/zkqiang'
