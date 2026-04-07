#!/bin/bash
# =============================================
# 一键部署脚本 - 股票筛选系统
# 运行: ./scripts/deploy.sh
# =============================================

set -e  # 遇到错误退出

echo "=========================================="
echo "股票筛选系统 - 一键部署"
echo "=========================================="

# 检查是否为root用户
if [ "$EUID" -ne 0 ]; then
    echo "请使用 sudo 运行此脚本"
    exit 1
fi

# 1. 更新系统
echo "[1/7] 更新系统..."
apt update && apt upgrade -y

# 2. 安装Python和依赖
echo "[2/7] 安装Python环境..."
apt install -y python3 python3-pip python3-venv nginx certbot python3-certbot-nginx

# 3. 创建应用目录
echo "[3/7] 创建应用目录..."
APP_DIR="/var/www/stock_filter"
mkdir -p $APP_DIR
mkdir -p $APP_DIR/logs

# 4. 复制代码（如果从本地上传）
if [ -d "./app" ]; then
    echo "[4/7] 复制代码到服务器..."
    cp -r ./app $APP_DIR/
    cp -r ./templates $APP_DIR/
    cp ./requirements.txt $APP_DIR/
    cp ./gunicorn_config.py $APP_DIR/
fi

# 5. 创建虚拟环境并安装依赖
echo "[5/7] 安装Python依赖..."
cd $APP_DIR
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# 6. 创建系统服务
echo "[6/7] 创建系统服务..."
cat > /etc/systemd/system/stock-filter.service << 'EOF'
[Unit]
Description=Stock Filter Web Service
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/stock_filter
Environment="PATH=/var/www/stock_filter/venv/bin"
ExecStart=/var/www/stock_filter/venv/bin/gunicorn -c /var/www/stock_filter/gunicorn_config.py app.stock_filter_web:app
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

# 7. 配置Nginx
echo "[7/7] 配置Nginx..."
cat > /etc/nginx/sites-available/stock-filter << 'EOF'
server {
    listen 80;
    server_name 你的域名或IP;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 300;
    }
}
EOF

# 启用站点
ln -sf /etc/nginx/sites-available/stock-filter /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx

# 启动服务
systemctl daemon-reload
systemctl enable stock-filter
systemctl restart stock-filter

echo ""
echo "=========================================="
echo "部署完成！"
echo "=========================================="
echo "服务状态: systemctl status stock-filter"
echo "日志查看: journalctl -u stock-filter -f"
echo "Nginx状态: systemctl status nginx"
echo ""
echo "请配置 config/.env 文件设置 TS_TOKEN"
echo "=========================================="
