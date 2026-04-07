#!/bin/bash
# 重启脚本
sudo systemctl restart stock-filter
echo "服务已重启"
sudo systemctl status stock-filter
