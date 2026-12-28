#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
爬虫启动入口（主进程）。

整体结构是「生产者-消费者」模型：
    SpiderProcess（生产者）--- Queue ---> WriterProcess（消费者）--- MySQL

主进程不负责爬数据也不负责写库，只负责两件事：
    1. 启动两个子进程；
    2. 充当“守护者”：写库进程在运行时，发现爬虫进程挂了就重新启动它。

运行方式（在项目根目录）：
    venv\\Scripts\\python.exe data\\run_spider.py
"""

from job_spider.process import SpiderProcess, WriterProcess
from multiprocessing import Queue
import time


def main():
    # 进程间通信用的队列：爬虫进程往里面 put 数据，写库进程从里面 get 数据
    queue = Queue()
    # 进程 I：爬虫（生产者），负责发请求、解析网页，产出 dict 数据
    p1 = SpiderProcess(queue)   # 进程1爬数据
    # 进程 II：写库（消费者），负责把 dict 数据写入 MySQL
    p2 = WriterProcess(queue)   # 进程2写数据
    p1.start()  # 启动爬虫进程
    p2.start()  # 启动写库进程

    # 主循环：只要写库进程还活着，就一直守护爬虫进程
    while p2.is_alive():
        # 爬虫进程意外退出了（比如请求报错、解析失败），就重新拉起一个新的
        # 注意：被拉起的爬虫会从头开始爬，靠 Redis 去重避免重复数据
        if not p1.is_alive():           # 爬虫进程挂了就重启它
            p1 = SpiderProcess(queue)
            p1.start()
        time.sleep(1)  # 每秒检查一次，避免空转占满 CPU

    # 写库进程已经退出（说明它认为爬取结束了），收尾：强制结束爬虫进程
    p1.terminate()
    p2.terminate()


# Windows 下 multiprocessing 使用 spawn 方式启动子进程，
# 子进程会重新 import 本模块，所以启动逻辑必须放在 __main__ 保护里，
# 否则子进程会再次执行 main() 导致无限创建进程。
if __name__ == '__main__':
    main()
