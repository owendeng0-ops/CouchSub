@echo off
setlocal
chcp 65001 >nul
title CouchSub - LAN Clock Test
cd /d "%~dp0"
echo [1] 联网测试    仅显示电脑时钟，不录音，也不需要游戏和字幕库。
where.exe py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys; assert sys.version_info >= (3,9)" >nul 2>nul
    if not errorlevel 1 goto pyok
)
where.exe python >nul 2>nul
if not errorlevel 1 (
    python -c "import sys; assert sys.version_info >= (3,9)" >nul 2>nul
    if not errorlevel 1 goto pythonok
)
where.exe uv >nul 2>nul
if not errorlevel 1 (
    uv run --no-project --python 3.12 bridge.py test
    goto done
)
echo.
echo 请先安装 Python 3.9+ 或 uv：
echo winget install --id=astral-sh.uv -e
echo https://docs.astral.sh/uv/getting-started/installation/
goto done
:pyok
py -3 -X utf8 bridge.py test
goto done
:pythonok
python -X utf8 bridge.py test
:done
pause
