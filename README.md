# stock_filter_cloud - 云服务器部署包

## 目录结构
```
stock_filter_cloud/
├── app/
│   ├── __init__.py
│   ├── stock_filter_web.py      # 主程序
│   ├── config.py                # 配置管理
│   ├── filters.py               # 筛选逻辑
│   ├── indicators.py            # 技术指标
│   └── cache.py                 # 缓存管理
├── static/
│   └── (前端文件)
├── templates/
│   └── index.html               # 前端页面
├── config/
│   └── .env.example             # 环境变量示例
├── scripts/
│   ├── deploy.sh                # 一键部署脚本
│   └── restart.sh               # 重启脚本
├── gunicorn_config.py           # Gunicorn配置
├── nginx.conf                   # Nginx配置
├── requirements.txt             # Python依赖
└── README.md                    # 说明文档
```

## 快速部署（SSH登录服务器后执行）

```bash
# 1. 下载代码
cd ~
git clone https://github.com/你的用户名/stock_filter_cloud.git
cd stock_filter_cloud

# 2. 一键部署
chmod +x scripts/deploy.sh
./scripts/deploy.sh

# 3. 配置Token
# 编辑 config/.env 文件，填入你的TS_TOKEN
nano config/.env

# 4. 重启服务
./scripts/restart.sh
```

## 访问地址

- http://你的服务器IP:5000 （内网）
- http://你的域名.com （外网，通过Nginx）