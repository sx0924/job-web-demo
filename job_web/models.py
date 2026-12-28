# -*- coding: utf-8 -*-
"""
数据库模型定义（ORM）：用 Python 类描述数据库表结构。

一共 4 张实际的表：
    User       -> user      求职者账号
    Company    -> company   企业账号 + 企业信息
    Job        -> job       职位
    Delivery   -> delivery  简历投递记录（求职者投某个职位）

另有 2 个抽象基类不建表：
    Base       -> 公共时间字段
    UserBase   -> User 和 Company 共用的账号字段（邮箱、密码、启用状态、角色）

常用操作：
    Model.query.filter(...).all() / .first() / .paginate(...)  查询
    db.session.add(obj); db.session.commit()                   新增/修改
    db.session.delete(obj); db.session.commit()                删除
"""

from datetime import datetime
from flask import url_for
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin, current_user
from sqlalchemy import event, DDL

# SQLAlchemy 扩展实例：在 app.py 的 register_extensions 里 db.init_app(app) 绑定应用
db = SQLAlchemy()

# 表单下拉选项用的常量列表（models 里定义、forms/模板/爬虫都会用）
FINANCE_STAGE = ['未融资', '天使轮', 'A轮', 'B轮', 'C轮', 'D轮及以上', '上市公司', '不需要融资']
FIELD = ['移动互联网', '电子商务', '金融', '企业服务', '教育', '文化娱乐', '游戏', 'O2O', '硬件']
EXP = ['不限', '1年', '1-3年', '3-5年', '5-10年', '10年以上']
EDUCATION = ['不限学历', '专科', '本科', '硕士', '博士']
# 企业默认 LOGO（没上传时使用）
DEFAULT_LOGO = 'https://www.zhipin.com/v2/chat_v2/images/v2/defaultlogov2.jpg'


class Base(db.Model):
    """抽象基类：不创建表，只给子类（Job/Delivery 等）提供公共字段。"""
    # __abstract__ = True 表示 SQLAlchemy 不会为这个类建表
    __abstract__ = True

    # 创建时间：插入时默认取当前时间
    created_at = db.Column(db.DateTime, default=datetime.now)
    # 更新时间：插入时默认当前时间，每次修改记录时自动刷新（onupdate）
    updated_at = db.Column(db.DateTime,
                           default=datetime.now,
                           onupdate=datetime.now)

    def __repr__(self):
        """打印/调试对象时的显示格式，例如 <Job: 后端工程师>"""
        return '<{}: {}>'.format(self.__class__.__name__, self.name)


class UserBase(Base, UserMixin):
    """抽象基类：个人用户(User)和企业(Company)共用的账号相关字段与方法。"""
    __abstract__ = True

    # 角色常量（数字越大权限越高，decorators.py 里按大小判断）
    ROLE_USER = 10     # 求职者
    ROLE_COMPANY = 20  # 企业
    ROLE_ADMIN = 30    # 管理员

    # 邮箱：唯一、不能为空（登录时用邮箱查找账号）
    email = db.Column(db.String(64), unique=True, nullable=False)
    # phone = db.Column(db.Integer, unique=True, index=True, nullable=False)
    # 密码：数据库列名是 password，非空。
    # 存的是哈希值而不是明文；Werkzeug 3 默认用 scrypt 算法，哈希字符串约 162 个字符，
    # 所以列长度用 256（原来 128 存不下）
    _password = db.Column('password', db.String(256), nullable=False)
    # 是否启用：禁用后不能登录（管理员后台使用），默认启用，加索引加速查询
    is_enable = db.Column(db.Boolean, default=True, index=True)

    @property
    def password(self):
        """读取 password 时返回内部存的哈希值（一般不会直接读它）。"""
        return self._password

    @password.setter
    def password(self, orig_password):
        """
        给 password 赋值时（如 user.password = '123456'）不会存明文，
        而是自动调用 generate_password_hash 生成带随机盐的哈希后存进 _password。
        """
        self._password = generate_password_hash(orig_password)

    def is_user(self):
        """当前账号是不是求职者。"""
        return self.role == self.ROLE_USER

    def is_company(self):
        """当前账号是不是企业。"""
        return self.role == self.ROLE_COMPANY

    def is_admin(self):
        """当前账号是不是管理员。"""
        return self.role == self.ROLE_ADMIN

    def check_password(self, password):
        """校验明文密码是否与存储的哈希匹配（登录时调用）。"""
        return check_password_hash(self._password, password)
    # 说明：UserMixin（flask_login）为这个类提供了 is_authenticated、is_active、
    # is_anonymous、get_id 等 Flask-Login 需要的属性和方法。
    # 同时继承 Base 的 created_at / updated_at 字段。但 Base.__abstract__ 为 True，
    # UserBase 自己也是 __abstract__ = True，真正的表由子类 User/Company 创建。


class User(UserBase):
    """求职者用户表。"""
    __tablename__ = 'user'

    # 主键：BigInteger（64 位整数）。
    # 密码/ID 设计：用户注册时手动写入一个很大的 id（时间戳*1e8），
    # 同时这里用 DDL 把自增起点设为 100000000，保证和 company 表的自增 id 不冲突，
    # 而 app.py 的 user_loader 正好是先查 user 再查 company 来区分登录身份
    id = db.Column(db.BigInteger, primary_key=True)
    name = db.Column(db.String(8), nullable=False)   # 姓名（2~8 个字符）
    resume = db.Column(db.String(128))               # 简历图片 URL（上传后保存的路径）
    role = db.Column(db.SmallInteger, default=UserBase.ROLE_USER)  # 角色，默认求职者


# 表创建完成后执行 SQL：把 user 表的自增起始值改成 100000000
# 注意：alembic 生成的迁移脚本不会包含这条语句，建表后需要手动执行一次
event.listen(User.__table__, "after_create", DDL("ALTER TABLE user AUTO_INCREMENT = 100000000"))


class Company(UserBase):
    """企业表（既是企业登录账号，也保存企业资料）。"""
    __tablename__ = 'company'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(32), unique=True, nullable=False)  # 企业名称（唯一）
    website = db.Column(db.String(256))   # 官网
    address = db.Column(db.String(64))    # 办公地址
    logo = db.Column(db.String(128), default=DEFAULT_LOGO)  # 企业 LOGO URL，有默认图
    role = db.Column(db.SmallInteger, default=UserBase.ROLE_COMPANY)  # 角色，默认企业
    # 融资进度
    finance_stage = db.Column(db.String(16))
    # 公司领域
    field = db.Column(db.String(16))
    # 简介
    description = db.Column(db.String(256))
    # 详情
    details = db.Column(db.Text)

    def enabled_jobs(self):
        """返回该企业在招（is_enable=True）的职位查询对象。
        jobs 来自 Job.company 关系的 backref 反向引用，lazy='dynamic' 可以继续 filter。"""
        return self.jobs.filter(Job.is_enable.is_(True))


class Job(Base):
    """职位表。"""
    __tablename__ = 'job'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)  # 职位名称
    # 薪资范围（单位：千元），不能为空，加索引便于排序/查询
    salary_min = db.Column(db.SmallInteger, nullable=False, index=True)
    salary_max = db.Column(db.SmallInteger, nullable=False, index=True)
    # 外键：所属企业 id。公司被删除时，其职位一起删除（级联 CASCADE）
    company_id = db.Column(db.Integer, db.ForeignKey('company.id', ondelete='CASCADE'))
    # ORM 关系：job.company 拿到公司对象；反向 company.jobs 拿到该公司所有职位
    # uselist=False 表示单个对象；backref + lazy='dynamic' 让 company.jobs 是查询对象
    company = db.relationship('Company', uselist=False, backref=db.backref('jobs', lazy='dynamic'))
    # 职位描述
    description = db.Column(db.Text)
    # 职位待遇（福利标签，富文本）
    treatment = db.Column(db.Text)
    # 经验要求
    exp = db.Column(db.String(16), default=EXP[0], index=True)
    # 学历要求
    education = db.Column(db.String(16), default=EDUCATION[0], index=True)
    # 工作城市
    city = db.Column(db.String(8), index=True)
    # 职位标签（逗号分隔的字符串）
    tags = db.Column(db.String(64))
    # 职位上线（上线=True 才能被看到/投递；下线=False 表示已下线）
    is_enable = db.Column(db.Boolean, default=True, index=True)

    @property
    def url(self):
        """职位详情页 URL。（原代码参数名写成了 course_id，实际未使用）"""
        return url_for('job.detail', course_id=self.id)

    @property
    def tag_list(self):
        """把 tags 字符串拆成列表（兼容中文逗号和英文逗号两种分隔）。"""
        if self.tags and '，' in self.tags:
            return self.tags.split('，')
        return self.tags.split(',')

    def is_applied(self):
        """当前登录用户是否已经投递过这个职位。"""
        delivery = current_user.delivery.filter_by(job_id=self.id).first()
        return delivery is not None


class Delivery(Base):
    """简历投递记录表：一个求职者投递一个职位产生一条记录。"""
    __tablename__ = 'delivery'

    # 投递状态常量
    STATUS_WAITTING = 1  # 等待企业处理
    STATUS_REJECT = 2    # 企业反馈不合适
    STATUS_ACCEPT = 3    # 企业反馈列入面试

    id = db.Column(db.Integer, primary_key=True)
    # 投递的职位 / 求职者 / 企业。外键删除策略都是 SET NULL：
    # 关联对象被删后，投递记录仍保留，外键字段变成 NULL
    job_id = db.Column(db.Integer, db.ForeignKey('job.id', ondelete='SET NULL'))
    job = db.relationship('Job', uselist=False, backref=db.backref('delivery', lazy='dynamic'))
    user_id = db.Column(db.BigInteger, db.ForeignKey('user.id', ondelete='SET NULL'))
    user = db.relationship('User', uselist=False, backref=db.backref('delivery', lazy='dynamic'))
    company_id = db.Column(db.Integer, db.ForeignKey('company.id', ondelete='SET NULL'))
    company = db.relationship('Company', uselist=False, backref=db.backref('delivery', lazy='dynamic'))
    resume = db.Column(db.String(128))            # 投递时使用的简历图片 URL（快照）
    status = db.Column(db.SmallInteger, default=STATUS_WAITTING, index=True)  # 当前状态
    company_response = db.Column(db.String(256))  # 企业反馈内容（预留字段）

    def accept(self):
        """企业将投递标记为“列入面试”。"""
        self.status = self.STATUS_ACCEPT

    def reject(self):
        """企业将投递标记为“不合适”。"""
        self.status = self.STATUS_REJECT
