#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
项目入口文件。

两种使用方式：
1. 直接运行：python manage.py
   启动 Flask 自带的开发服务器（默认 http://127.0.0.1:5000）。

2. 给 Flask CLI 使用：
   set FLASK_APP=manage.py
   flask db init / migrate / upgrade   （数据库迁移命令）
   flask run                            （启动服务）
   Flask CLI 会自动在本模块里找名为 app 或 create_app 的对象。

注意：app 在模块顶层就创建了，所以 FLASK_APP=manage.py 时，
flask db 命令执行前就会加载整个应用（包括数据库、蓝图等）。
"""

from job_web.app import create_app

# 用开发环境配置创建应用实例
# configs 里的 'development' 对应 DevelopmentConfig（见 job_web/config.py）
app = create_app('development')

# 只有直接运行本文件时才启动服务器；被 import 时（比如 flask CLI 加载）不启动
if __name__ == '__main__':
    app.run()
