#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试数据生成脚本（使用 Faker 库生成随机假数据）。

用途：本地开发时网站一开始是空的，跑一下这个脚本可以得到：
    - 30 个求职者 User
    - 30 个企业 Company
    - 50 个职位 Job（随机挂到上面 30 个企业下面）

运行方式（在项目根目录）：
    venv\\Scripts\\python.exe data\\test_data.py

注意：Flask-SQLAlchemy 的 db.session 必须在「应用上下文」里使用，
所以 __main__ 入口里先 create_app() 再 with app.app_context()。
"""

import os
import sys

# 确保项目根目录在 sys.path 中，直接运行本脚本时也能导入 job_web
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from faker import Faker
from job_web.models import db, User, Company, Job
import random
from job_web.forms import EXP, EDUCATION, FINANCE_STAGE, FIELD
import time

# 两个 Faker 实例：
#   fake    —— 中文数据（姓名、词语等）
#   fake_en —— 英文数据（生成邮箱 fake_en.email()）
fake = Faker('zh_CN')
fake_en = Faker()


class FakerData(object):
    """生成测试数据：fake_user() 生成用户+企业，fake_job() 生成职位。"""

    def fake_user(self):
        """循环 30 次，每次创建一个求职者 User 和一个企业 Company。"""
        for _ in range(30):
            # ---------- 求职者 ----------
            c = User()
            # 和注册逻辑一样手动指定大 id（时间戳 × 1e8）
            c.id = int(time.time() * 100000000)
            c.name = fake.word()              # 随机中文词作为姓名
            c.email = fake_en.email()         # 随机邮箱（唯一）
            # c.phone = random.randint(13900000000, 13999999999)
            c.password = '123456'             # 密码会在 setter 中自动哈希
            db.session.add(c)                 # 加入 session
            db.session.commit()               # 提交，真正写入数据库

            # ---------- 企业 ----------
            d = Company()
            # 4 个随机词拼成企业名（配合 unique 约束降低重名概率）
            d.name = fake.word() + fake.word() + fake.word() + fake.word()
            d.email = fake_en.email()
            # d.phone = random.randint(13900000000, 13999999999)
            d.password = '123456'
            d.logo = 'https://www.zhipin.com/v2/chat_v2/images/v2/defaultlogov2.jpg'
            d.address = fake.word()
            d.field = random.choice(FIELD)                 # 行业领域，从常量列表随机选
            d.finance_stage = random.choice(FINANCE_STAGE) # 融资阶段，随机选
            d.description = fake.word()
            d.details = fake.word()
            db.session.add(d)
            db.session.commit()

    def fake_job(self):
        """生成 50 个职位，随机分配给已有的企业。"""
        companies = Company.query.all()  # 先取出所有企业对象
        for _ in range(50):
            job = Job()
            job.name = fake.word() + '工程师'  # 随机词 + 工程师
            # 从几个常见的薪资区间里随机选一个（单位：千元）
            job.salary_min, job.salary_max = random.choice([
                (3, 5), (5, 8), (7, 10), (10, 30), (50, 100)])
            job.company = random.choice(companies)  # 随机关联一家企业（自动填 company_id）
            job.exp = random.choice(EXP)
            job.education = random.choice(EDUCATION)
            job.city = random.choice(('北京', '上海', '广州'))
            job.description = fake.word()
            job.treatment = fake.word()
            # 4 个随机词用英文逗号拼成职位标签
            job.tags = '%s,%s,%s,%s' % (fake.word(), fake.word(), fake.word(), fake.word())
            db.session.add(job)
            db.session.commit()


def run():
    """入口函数：先造用户/企业，再造职位（职位要引用企业，所以顺序不能反）。"""
    f = FakerData()
    f.fake_user()
    f.fake_job()


if __name__ == '__main__':
    # Flask-SQLAlchemy 需要应用上下文才能操作 db.session
    from job_web.app import create_app
    app = create_app('development')
    with app.app_context():
        run()
        print('测试数据生成完成: user=%d, company=%d, job=%d' % (
            User.query.count(), Company.query.count(), Job.query.count()))
