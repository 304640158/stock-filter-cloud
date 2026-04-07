# -*- coding: utf-8 -*-
"""
配置管理 - 从环境变量读取配置
"""
import os
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()


class Config:
    """应用配置"""
    
    # Tushare Token（必填）
    TS_TOKEN = os.getenv('TS_TOKEN', '')
    
    # PushPlus Token（可选，用于微信推送）
    PUSHPLUS_TOKEN = os.getenv('PUSHPLUS_TOKEN', '')
    
    # 筛选参数
    MIN_CONDITIONS = int(os.getenv('MIN_CONDITIONS', '5'))  # 最少满足条件数
    MIN_SCORE = int(os.getenv('MIN_SCORE', '60'))           # 最低评分
    RSI_MIN = int(os.getenv('RSI_MIN', '50'))               # RSI最小值
    RSI_MAX = int(os.getenv('RSI_MAX', '55'))               # RSI最大值
    
    # 服务器配置
    HOST = os.getenv('HOST', '0.0.0.0')
    PORT = int(os.getenv('PORT', '5000'))
    
    # 并行线程数
    MAX_WORKERS = int(os.getenv('MAX_WORKERS', '8'))
    
    # 风控参数
    POSITION_RISK = float(os.getenv('POSITION_RISK', '0.02'))  # 单笔风险敞口


config = Config()
