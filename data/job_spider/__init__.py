# -*- coding: utf-8 -*-
"""
job_spider 包：爬虫相关模块。

    config.py   配置（MySQL、Redis、请求头 UA、日志）
    dbop.py     数据库封装 SqlOperator + Redis 去重器 Dupefilter
    spider.py   爬虫核心类 LaGouSpider（发请求、解析、yield 数据）
    process.py  多进程：SpiderProcess（生产者）+ WriterProcess（消费者）
入口脚本在上级目录的 run_spider.py。
"""

# 原作者信息（仅元数据，无功能作用）
__author__ = 'zkqiang'
__github__ = 'https://github.com/zkqiang'
