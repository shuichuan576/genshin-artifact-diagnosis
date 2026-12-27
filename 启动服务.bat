@echo off
cd /d "%~dp0"
title 圣遗物诊断台 - 本地查询服务
echo 正在启动本地服务，浏览器将自动打开页面...
where python >nul 2>nul
if %errorlevel%==0 (
  python server.py
) else (
  where py >nul 2>nul
  if %errorlevel%==0 (
    py server.py
  ) else (
    echo 未检测到 Python，请先安装 Python 3 后重试。
    pause
  )
)
