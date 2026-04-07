# -*- coding: utf-8 -*-
"""
Gunicorn 配置文件 - 适合云服务器
"""
import multiprocessing

# 绑定地址
bind = "0.0.0.0:5000"

# 工作进程数
workers = multiprocessing.cpu_count() * 2 + 1

# 工作模式
worker_class = "sync"

# 超时时间（秒）- 筛选需要较长时间
timeout = 300

#Keepalive时间
keepalive = 5

# 守护进程模式（生产环境开启）
daemon = False

# 日志
accesslog = "/var/www/stock_filter/logs/access.log"
errorlog = "/var/www/stock_filter/logs/error.log"
loglevel = "info"

# 进程名
proc_name = "stock_filter"

# 预加载应用（共享内存，减少内存占用）
preload_app = True

# 最大请求数后重启worker（防止内存泄漏）
max_requests = 1000
max_requests_jitter = 50
