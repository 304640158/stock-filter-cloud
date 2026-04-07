# -*- coding: utf-8 -*-
"""
股票筛选系统 - 云服务器版本
"""
from flask import Flask, render_template, jsonify
from app.config import config
import tushare as ts
import pandas as pd
import numpy as np
import datetime
import json
import random
import time
from threading import Lock
from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import os

app = Flask(__name__)

# 初始化tushare
pro = ts.pro_api(config.TS_TOKEN)

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s', datefmt='%H:%M:%S')

# ============================================================
# 缓存（内存模式，适合云服务器）
# ============================================================
CACHE = {
    'stocks': None,
    'stocks_time': 0,
    'market': None,
    'market_time': 0,
    'data': None,
}
CACHE_LOCK = Lock()

API_CALL_DELAY = 0.15
API_COUNTER = {'count': 0, 'reset_time': time.time()}
API_LOCK = Lock()

# ============================================================
# 工具函数
# ============================================================
def control_api_rate():
    global API_COUNTER
    with API_LOCK:
        now = time.time()
        if now - API_COUNTER['reset_time'] > 60:
            API_COUNTER = {'count': 0, 'reset_time': now}
        if API_COUNTER['count'] >= 700:
            wait = 60 - (now - API_COUNTER['reset_time']) + 2
            time.sleep(wait)
            API_COUNTER = {'count': 0, 'reset_time': time.time()}
        API_COUNTER['count'] += 1
        time.sleep(API_CALL_DELAY)


def get_latest_date():
    try:
        control_api_rate()
        end = datetime.datetime.now().strftime('%Y%m%d')
        start = (datetime.datetime.now() - datetime.timedelta(days=15)).strftime('%Y%m%d')
        cal = pro.trade_cal(exchange='', start_date=start, end_date=end, is_open='1')
        if not cal.empty:
            return max(cal['cal_date'].tolist())
    except:
        pass
    return (datetime.datetime.now() - datetime.timedelta(days=1)).strftime('%Y%m%d')


def get_market_sentiment():
    global CACHE
    with CACHE_LOCK:
        if CACHE['market'] and time.time() - CACHE['market_time'] < 300:
            return CACHE['market']
    
    latest_date = get_latest_date()
    sentiment = {
        'latest_date': latest_date,
        'shanghai': {'pct': 0, 'status': 'neutral'},
        'market_status': 'neutral',
        'can_trade': True,
        'limit_up_count': 0,
        'limit_down_count': 0
    }
    
    try:
        control_api_rate()
        df_sh = pro.index_daily(ts_code='000001.SH', end_date=latest_date, start_date=latest_date)
        if df_sh is not None and not df_sh.empty:
            pct = df_sh.iloc[0]['pct_chg']
            sentiment['shanghai']['pct'] = round(pct, 2)
            if pct < -1.5:
                sentiment['market_status'] = 'danger'
                sentiment['can_trade'] = False
            elif pct < -0.5:
                sentiment['market_status'] = 'bad'
            elif pct > 1:
                sentiment['market_status'] = 'excellent'
    except Exception as e:
        logging.error(f"获取大盘失败: {e}")
    
    with CACHE_LOCK:
        CACHE['market'] = sentiment
        CACHE['market_time'] = time.time()
    
    return sentiment


def get_all_stocks():
    global CACHE
    with CACHE_LOCK:
        if CACHE['stocks'] and time.time() - CACHE['stocks_time'] < 86400:
            return CACHE['stocks']
    
    for _ in range(3):
        try:
            control_api_rate()
            df = pro.stock_basic(exchange='', list_status='L', fields='ts_code,name,industry')
            codes = []
            for _, row in df.iterrows():
                code = row['ts_code']
                name = row['name']
                # 排除创业板、科创板、北交所、ST
                if code.startswith(('688', '300', '83', '87', '4')):
                    continue
                if name.startswith('*ST') or name.startswith('ST'):
                    continue
                codes.append((code, name, row.get('industry', '')))
            
            with CACHE_LOCK:
                CACHE['stocks'] = codes
                CACHE['stocks_time'] = time.time()
            logging.info(f"获取到 {len(codes)} 只股票")
            return codes
        except Exception as e:
            logging.error(f"获取股票失败: {e}")
            time.sleep(2)
    return []


# ============================================================
# 技术指标计算
# ============================================================
def calc_indicators(df):
    df = df.sort_values('trade_date').reset_index(drop=True)
    
    # 均线
    df['ma5'] = df['close'].rolling(5, min_periods=1).mean()
    df['ma10'] = df['close'].rolling(10, min_periods=1).mean()
    df['ma20'] = df['close'].rolling(20, min_periods=1).mean()
    
    # MACD
    e12 = df['close'].ewm(span=12, adjust=False).mean()
    e26 = df['close'].ewm(span=26, adjust=False).mean()
    df['dif'] = e12 - e26
    df['dea'] = df['dif'].ewm(span=9, adjust=False).mean()
    df['macd'] = (df['dif'] - df['dea']) * 2
    
    # RSI
    delta = df['close'].diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    df['rsi'] = 100 - 100 / (1 + gain / loss)
    
    # 成交量
    df['vol_ma5'] = df['vol'].rolling(5, min_periods=1).mean()
    df['vol_ma10'] = df['vol'].rolling(10, min_periods=1).mean()
    df['vol_ratio'] = df['vol'] / (df['vol_ma10'] + 1e-9)
    
    # ATR
    high_low = df['high'] - df['low']
    high_close = abs(df['high'] - df['close'].shift())
    low_close = abs(df['low'] - df['close'].shift())
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    df['atr'] = tr.rolling(14, min_periods=1).mean()
    
    # 波动率
    returns = df['close'].pct_change()
    df['volatility'] = returns.rolling(20).std() * np.sqrt(252)
    
    # 布林带
    df['boll_mid'] = df['close'].rolling(20, min_periods=1).mean()
    df['boll_std'] = df['close'].rolling(20, min_periods=1).std()
    df['boll_up'] = df['boll_mid'] + 2 * df['boll_std']
    df['boll_low'] = df['boll_mid'] - 2 * df['boll_std']
    
    return df


# ============================================================
# 筛选条件
# ============================================================
class StockFilter:
    def __init__(self, df):
        self.df = df
        self.conditions = {}
        self.condition_names = []
    
    def check_all(self):
        if len(self.df) < 20:
            return 0
        
        lat = self.df.iloc[-1]
        
        # 1. 量能爆发
        vol_mean = self.df.tail(20)['vol'].mean()
        cond1 = all(self.df.tail(2)['vol'] > vol_mean * 3)
        self.conditions['vol_burst'] = cond1
        if cond1:
            self.condition_names.append('量能爆发')
        
        # 2. 多头排列
        cond2 = (lat['close'] > lat['ma5'] > lat['ma10'] > lat['ma20'])
        self.conditions['bull_align'] = cond2
        if cond2:
            self.condition_names.append('多头排列')
        
        # 3. 三连阳
        prices = self.df.tail(3)['close'].values
        cond3 = all(prices[i] < prices[i+1] for i in range(2))
        self.conditions['three_up'] = cond3
        if cond3:
            self.condition_names.append('三连阳')
        
        # 4. 动量突破
        prev5 = self.df.tail(6).iloc[:-1]
        cond4 = (lat['close'] > prev5['high'].max() and lat['vol'] > prev5['vol'].mean() * 1.5)
        self.conditions['momentum_break'] = cond4
        if cond4:
            self.condition_names.append('动量突破')
        
        # 5. 盘中强势
        daily_range = (lat['high'] - lat['low']) / lat['close']
        entity = lat['close'] - lat['open']
        upper_shadow = lat['high'] - lat['close']
        cond5 = (entity > 0 and daily_range < 0.08 and upper_shadow < entity * 0.5)
        self.conditions['strength'] = cond5
        if cond5:
            self.condition_names.append('盘中强势')
        
        # 6. 涨停潜力
        if entity > 0:
            pct_to_limit = (lat['close'] * 1.1 - lat['close']) / lat['close']
            cond6 = (pct_to_limit < 0.02 and lat['close'] == lat['high'] and lat['vol'] > lat['vol_ma5'])
        else:
            cond6 = False
        self.conditions['limit_up'] = cond6
        if cond6:
            self.condition_names.append('涨停潜力')
        
        # 7. RSI最佳（50-55）
        cond7 = config.RSI_MIN <= lat['rsi'] <= config.RSI_MAX
        self.conditions['rsi_optimal'] = cond7
        if cond7:
            self.condition_names.append('RSI最佳')
        
        # 8. MACD多头
        cond8 = lat['dif'] > lat['dea'] and lat['macd'] > 0
        self.conditions['macd_bull'] = cond8
        if cond8:
            self.condition_names.append('MACD多头')
        
        # 9. BOLL强势
        cond9 = lat['close'] > lat['boll_mid']
        self.conditions['boll_above'] = cond9
        if cond9:
            self.condition_names.append('BOLL强势')
        
        # 10. 波动率可控
        cond10 = lat['volatility'] < 0.4
        self.conditions['risk_ok'] = cond10
        if cond10:
            self.condition_names.append('风险可控')
        
        return sum([cond1, cond2, cond3, cond4, cond5, cond6, cond7, cond8, cond9, cond10])
    
    def get_score(self):
        if not self.conditions:
            return 0
        
        lat = self.df.iloc[-1]
        score = sum(self.conditions.values()) * 10
        
        if lat.get('vol_ratio', 0) > 2:
            score += 5
        if 40 <= lat.get('rsi', 50) <= 60:
            score += 5
        if lat['dif'] > lat['dea'] and lat['dif'] > 0:
            score += 5
        
        return min(100, score)
    
    def get_buy_sell_price(self):
        lat = self.df.iloc[-1]
        atr = lat['atr']
        buy_price = round(lat['close'] * 0.995, 2)
        stop_loss = round(lat['close'] - 2 * atr, 2)
        risk = buy_price - stop_loss
        return {
            'buy_price': buy_price,
            'sell_price': round(buy_price * 1.02, 2),
            'stop_loss': stop_loss,
            'take_profit_1': round(buy_price + risk * 1.5, 2),
            'take_profit_2': round(buy_price + risk * 3, 2),
            'atr': round(atr, 2)
        }


# ============================================================
# 单只股票处理
# ============================================================
def process_stock(code, name, industry, df):
    try:
        stock_df = df[df['ts_code'] == code].copy()
        if len(stock_df) < 20:
            return None
        
        stock_df = calc_indicators(stock_df)
        filter_obj = StockFilter(stock_df)
        cond_count = filter_obj.check_all()
        
        if cond_count < config.MIN_CONDITIONS:
            return None
        
        score = filter_obj.get_score()
        if score < config.MIN_SCORE:
            return None
        
        lat = stock_df.iloc[-1]
        buy_sell = filter_obj.get_buy_sell_price()
        
        return {
            'code': code,
            'name': name,
            'industry': industry,
            'close': round(lat['close'], 2),
            'pct_chg': round(lat.get('pct_chg', 0), 2),
            'cond_count': cond_count,
            'score': score,
            'conditions': filter_obj.condition_names,
            'ma5': round(lat['ma5'], 2),
            'ma10': round(lat['ma10'], 2),
            'ma20': round(lat['ma20'], 2),
            'rsi': round(lat['rsi'], 1),
            'macd': round(lat['macd'], 3),
            'vol_ratio': round(lat.get('vol_ratio', 0), 2),
            'atr': buy_sell['atr'],
            'buy_price': buy_sell['buy_price'],
            'sell_price': buy_sell['sell_price'],
            'stop_loss': buy_sell['stop_loss'],
            'take_profit_1': buy_sell['take_profit_1'],
            'take_profit_2': buy_sell['take_profit_2'],
        }
    except:
        return None


# ============================================================
# 筛选主函数
# ============================================================
def filter_stocks():
    all_stocks = get_all_stocks()
    if not all_stocks:
        return {'error': '获取股票列表失败'}
    
    market = get_market_sentiment()
    latest_date = market.get('latest_date', get_latest_date())
    
    # 获取全量数据
    global CACHE
    with CACHE_LOCK:
        if CACHE['data'] is None:
            return {'error': '数据加载中，请稍后', 'market': market}
        df = CACHE['data']
    
    results = []
    start_time = time.time()
    
    with ThreadPoolExecutor(max_workers=config.MAX_WORKERS) as executor:
        futures = {executor.submit(process_stock, c, n, i, df): c for c, n, i in all_stocks}
        for future in as_completed(futures):
            result = future.result()
            if result:
                results.append(result)
    
    results.sort(key=lambda x: (-x['score'], -x['cond_count']))
    elapsed = time.time() - start_time
    
    logging.info(f"筛选完成，耗时 {elapsed:.1f}秒，找到 {len(results)} 只")
    
    return {
        'results': results[:100],
        'total': len(results),
        'elapsed': round(elapsed, 1),
        'date': latest_date,
        'market': market
    }


# ============================================================
# 数据预加载
# ============================================================
def preload_data():
    """预加载股票数据到内存"""
    global CACHE
    logging.info("开始预加载数据...")
    
    all_stocks = get_all_stocks()
    latest_date = get_latest_date()
    start = (datetime.datetime.strptime(latest_date, "%Y%m%d") - datetime.timedelta(days=90)).strftime("%Y%m%d")
    
    all_data = []
    for i, (code, name, industry) in enumerate(all_stocks):
        try:
            control_api_rate()
            stock_df = pro.daily(ts_code=code, start_date=start, end_date=latest_date)
            if stock_df is not None and not stock_df.empty:
                all_data.append(stock_df)
        except:
            continue
        
        if (i + 1) % 500 == 0:
            logging.info(f"已加载 {i + 1}/{len(all_stocks)} 只")
    
    if all_data:
        df = pd.concat(all_data, ignore_index=True)
        with CACHE_LOCK:
            CACHE['data'] = df
        logging.info(f"数据预加载完成，共 {len(df)} 条记录")
    
    return True


# ============================================================
# Flask路由
# ============================================================
@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/filter')
def api_filter():
    result = filter_stocks()
    return jsonify(result)


@app.route('/api/market')
def api_market():
    return jsonify(get_market_sentiment())


@app.route('/api/reload')
def api_reload():
    """手动刷新数据"""
    from threading import Thread
    Thread(target=preload_data, daemon=True).start()
    return jsonify({'status': 'reloading'})


# ============================================================
# 启动
# ============================================================
if __name__ == '__main__':
    logging.info("=" * 50)
    logging.info("股票筛选系统 V3.0 云端版")
    logging.info("=" * 50)
    
    # 预加载数据
    preload_data()
    
    app.run(host='0.0.0.0', port=config.PORT, debug=False, threaded=True)
