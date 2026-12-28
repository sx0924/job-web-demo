#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
两个子进程的定义（生产者-消费者模型）：

    SpiderProcess（进程 I，生产者）
        调用 LaGouSpider.crawl() 生成器，把一条条 dict 数据放进 Queue。

    WriterProcess（进程 II，消费者）
        从 Queue 里取出 dict，按 type 不同分别写入 Company / Job 表。

两个进程之间只通过 Queue 通信，不共享内存，所以爬取慢不会卡住写库。
"""

from multiprocessing import Process
from .spider import LaGouSpider
from .config import LOGGING_CONF
from .dbop import SqlOperator
import logging
from logging.config import dictConfig
from faker import Faker
from datetime import datetime, timedelta
import queue
import random
import os
import sys
# 把项目根目录加入 sys.path，使 job_web 可以被导入（子进程同样需要）
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
from job_web.models import Company, Job


class SpiderProcess(Process):
    """爬虫进程（生产者）：负责发请求、解析，产出数据放进队列。"""

    def __init__(self, data_queue):
        Process.__init__(self)
        # 父进程传进来的队列对象，子进程里直接可用（multiprocessing.Queue 支持跨进程）
        self.data_queue = data_queue

    def iter_spider(self, spider):
        """对爬虫类的`crawl`方法进行迭代，数据送入队列传给另一进程"""
        # crawl() 是一个生成器函数：每次迭代（for ... in）才真正执行一轮网络请求，
        # 遇到 yield 就暂停并返回一条数据，下次迭代从暂停处继续。
        generator = spider.crawl()
        if generator:
            # 注意：这里调用 spider.crawl() 又新建了一个生成器，
            # 上面那行 generator 实际没有使用（原代码的小瑕疵，不影响功能）
            for result in spider.crawl():
                if not result:
                    continue
                # 把一条数据放入队列，写库进程那边的 get() 就能取到
                self.data_queue.put(result)
        # 发送结束信号，写库进程收到 'end' 后……注意：WriterProcess 当前没专门处理字符串消息，
        # 它会在超时后才退出（见下方 WriterProcess.run 的说明）
        self.data_queue.put('end')
        logger = logging.getLogger('root')
        logger.info('%s 爬虫已结束' % spider.__class__.__name__)

    def run(self):
        """子进程启动后自动执行的入口方法（由 p.start() 触发）。"""
        # 每个子进程独立配置日志（Windows 子进程不会继承父进程的 logging 配置）
        dictConfig(LOGGING_CONF)
        logger = logging.getLogger('root')
        logger.info('进程-I 已启动')
        # 构造时会连接 Redis（去重器）和创建数据库 Session（SqlOperator）
        spider = LaGouSpider()
        self.iter_spider(spider)


class WriterProcess(Process):
    """写数据进程（消费者）：从队列取数据写入 MySQL。"""

    def __init__(self, data_queue):
        Process.__init__(self)
        self.data_queue = data_queue

    def run(self):
        dictConfig(LOGGING_CONF)
        logger = logging.getLogger('root')
        logger.info('进程-II 已启动')
        # Faker 用来给爬来的公司随机生成一个邮箱（Company 表的 email 是必填且唯一）
        fake_en = Faker()
        # 游标：记录“当前正在处理的职位属于哪家公司”。
        # 收到公司消息后会更新它，后面的职位消息就挂到这个 company_id 下。
        company_id = 1
        sql = SqlOperator()
        while True:
            try:
                # 阻塞等待队列数据，最多等 600 秒；
                # 超过 600 秒没数据就认为爬虫已经结束，退出本进程
                result = self.data_queue.get(timeout=600)
            except queue.Empty:
                logger.info('Done!')
                return
            # 数据分两类：公司消息 / 职位消息
            if result.get('type') == 'company':
                logger.debug(result)
                if result.get('company_id'):
                    # 爬虫查库发现这家公司已存在，只发来一条 {"company_id": x} 的提示，
                    # 这里不需要新建公司，只更新游标后跳过
                    logger.debug('已存在的企业ID: %s' % result.get('company_id'))
                    company_id = result.get('company_id')
                    continue
                # --- 新建一家公司 ---
                company = Company()
                attrs = ['name', 'logo', 'address', 'field', 'finance_stage',
                         'description', 'details', 'website']
                # 批量把 result 字典里对应的字段赋值到 company 对象上
                list(map(lambda k: setattr(company, k, result.get(k)), attrs))
                # 数据库要求必填的字段，爬虫数据里没有，补上
                company.email = fake_en.email()
                # company.phone = random.randint(13000000000, 18999999999)
                company.password = '123456'  # 密码设置在 setter 中会自动哈希
                sql.add_commit(company)  # 写入 company 表
                # 写入后自增 id 才生成，按名字查回来存进游标，供后面的职位使用
                company_id = sql.get_company_id(result['name'])

            elif result.get('type') == 'job':
                logger.debug(result)
                job = Job()
                try:
                    # salary 形如 "15k-25k"：去掉 k，按 '-' 拆成最低/最高两个值
                    # Job.salary_min / salary_max 是整型列，会隐式转换
                    job.salary_min, job.salary_max = result.get(
                        'salary').replace('k', '').replace('K', '').split('-')
                except ValueError:
                    # 薪资格式不合法（比如 "面议"）就直接丢弃这条职位
                    continue
                # 挂到当前游标指向的公司下
                job.company_id = company_id
                attrs = ['name', 'exp', 'education', 'city', 'description',
                         'treatment', 'tags']
                list(map(lambda k: setattr(job, k, result.get(k)), attrs))
                # 给发布时间加一个随机偏移（过去约 3 周 ~ 未来约 8 小时），
                # 防止所有职位时间一模一样，也让首页按 updated_at 排序看起来更自然
                random_time = datetime.now() + timedelta(minutes=random.randint(-30000, 500))
                job.updated_at = random_time
                job.created_at = random_time
                sql.add_commit(job)  # 写入 job 表
