#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
爬虫的底层工具类：
    SqlOperator  —— 封装 MySQL 的增/查操作（写数据、按公司名查 id）
    Dupefilter   —— 封装 Redis 集合，用来给已爬过的 URL 去重
"""

import os
import sys
import redis
import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm.exc import NoResultFound
from .config import MYSQL_URL, HOST, PORT, KEY_NAME

# 把项目根目录加入 sys.path，保证在任何工作目录下都能导入 job_web
# 当前文件路径: <项目根>/data/job_spider/dbop.py
# __file__ -> dbop.py；dirname 三次依次得到 job_spider、data、项目根
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
# 复用 web 项目里的 SQLAlchemy 模型，保证爬虫写入的数据和网站读取的数据结构一致
from job_web.models import Company


class SqlOperator(object):
    """数据库操作封装：每个实例持有一个独立的 SQLAlchemy Session。"""

    def __init__(self):
        # create_engine 只负责创建“连接引擎”，此时还没有真正连接数据库
        engine = create_engine(MYSQL_URL)
        # sessionmaker 是一个工厂：调用它得到一个 Session 对象
        db_session = sessionmaker(bind=engine)
        self.session = db_session()
        self.logger = logging.getLogger('root')

    def add_commit(self, data):
        """把 ORM 对象写入数据库并提交事务；失败则回滚，避免坏数据卡住后续写入。"""
        self.session.add(data)
        try:
            self.session.commit()
        except Exception as e:
            # 提交失败（比如字段超长、唯一键冲突）必须 rollback 重置 Session 状态
            self.session.rollback()
            self.logger.error(e)

    def get_company_id(self, name):
        """按公司名查数据库，返回公司 id；查不到返回 None（用于判断公司是否已入库）。"""
        try:
            company = self.session.query(Company).filter(
                Company.name == name).one()
            return company.id
        except NoResultFound:
            # .one() 查不到任何记录会抛 NoResultFound，这里转换成一个明确的 None
            return None


class Dupefilter(object):
    """URL 去重器：利用 Redis 的 SET（集合）实现“已经处理过的链接只处理一次”。"""

    def __init__(self):
        # 集合的键名，所有已爬过的职位 URL 都存在这个集合里，例如：
        #   key='job'  ->  {'https://www.lagou.com/jobs/101.html', '.../102.html', ...}
        self.key = KEY_NAME
        # Redis 3.0 不支持 RESP3(HELLO)，显式使用 RESP2 避免 redis-py 8 的警告
        self._conn = redis.StrictRedis(
            host=HOST, port=PORT, max_connections=20, decode_responses=True,
            protocol=2, socket_connect_timeout=5)

    def add(self, url):
        """
        把 url 加入集合：
            返回 1 —— 之前没有，本次新加入（说明该 URL 还没爬过）
            返回 0 —— 集合里已存在（说明该 URL 已经爬过）
        SADD 是 Redis 的原子操作，多进程/多次运行也不会重复。
        """
        return self._conn.sadd(self.key, url)
