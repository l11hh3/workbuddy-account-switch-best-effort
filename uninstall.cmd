@echo off
chcp 65001 >nul
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 goto manual

python switch.py startup off
echo.
echo 已取消开机自启。
echo.
echo 如果确定不再使用，可以手动删除这个文件夹：
echo   %USERPROFILE%\.workbuddy\account-switch
echo （里面是登录态快照和数据库备份，删掉不影响 WorkBuddy 本身）
pause
exit /b 0

:manual
echo 没找到 python。请手动删除注册表项：
echo   HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run
echo   名称：WorkBuddyAccountPanel
pause
