#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
爬虫用到的全部配置：数据库连接、Redis 地址、请求头、日志配置。
统一放在这里，改配置只需要改这一个文件。
"""

# SQLAlchemy 数据库连接串
# 格式：mysql+驱动名://用户名:密码@主机:端口/库名?字符集
# 这里复用 job_web 项目的 MySQL 库，爬到的数据直接写进 web 网站的表里
MYSQL_URL = 'mysql+mysqldb://root:1@127.0.0.1:3306/job_web?charset=utf8'

# 去重所用的 Redis 配置
HOST = 'localhost'   # Redis 服务地址
PORT = 6379          # Redis 服务端口（默认 6379）
KEY_NAME = 'job'     # 用来存“已爬过职位 URL”的 Redis 集合（SET）的键名

# 请求头：伪装成正常的浏览器访问，减少被网站识别为爬虫的概率
UA = {
        'Accept': 'text/html,application/xhtml+xml,application/xml;'
                  'q=0.9,image/webp,image/apng,*/*;q=0.8',
        'Accept-Encoding': 'gzip, deflate, br',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Connection': 'keep-alive',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                      'AppleWebKit/537.36 (KHTML, like Gecko) '
                      'Chrome/64.0.3282.119 Safari/537.36',
        'Upgrade-Insecure-Requests': '1'
}

# 日志配置（Python 标准库 logging 的 dictConfig 格式）
# 作用：每个子进程启动时加载一次，日志同时输出到 log.txt 文件和控制台
LOGGING_CONF = {'version': 1,
                # False 表示不关闭项目里其他库（如 SQLAlchemy）已有的 logger
                'disable_existing_loggers': False,
                # 日志格式：时间 [级别] 内容
                'formatters': {'fh_format': {'format': '%(asctime)s [%(levelname)s] %(message)s'},
                               'sh_format': {'format': '%(asctime)s [%(levelname)s] %(message)s',
                                             # 控制台格式的时间只显示 时:分:秒
                                             'datefmt': '%H:%M:%S'
                                             }
                               },
                # 日志输出目标（handler）：fh=写文件，sh=打控制台
                'handlers': {'fh': {'level': 'DEBUG',
                                    'formatter': 'fh_format',
                                    'class': 'logging.FileHandler',
                                    'filename': './log.txt'  # 相对当前工作目录
                                    },
                             'sh': {'level': 'INFO',  # 控制台只看 INFO 及以上，避免刷屏
                                    'formatter': 'sh_format',
                                    'class': 'logging.StreamHandler'
                                    }
                             },
                # root logger：所有模块用 logging.getLogger('root') 拿到的就是它
                'loggers': {'root': {'handlers': ['fh', 'sh'],
                                     'level': 'DEBUG',
                                     'encoding': 'utf8'
                                     }
                            }
                }
