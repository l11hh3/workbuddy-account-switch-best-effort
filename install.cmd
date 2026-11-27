@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo 没找到 python。请先安装 Python 3.9+ 并勾选 "Add python.exe to PATH"：
  echo https://www.python.org/downloads/
  echo.
  pause
  exit /b 1
)

echo.
echo [1/3] 保存当前登录的账号
python switch.py save
echo.
echo [2/3] 设置开机自启
python switch.py startup on
echo.
echo [3/3] 打开面板
start "" pythonw panel.py
echo.
echo 完成。想切到另一个账号时，先在那边登录一次，再运行本文件即可。
pause
