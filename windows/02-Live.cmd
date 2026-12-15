@echo off
setlocal
chcp 65001 >nul
title CouchSub - Live Captions
cd /d "%~dp0"
where.exe py >nul 2>nul
if not errorlevel 1 (
    py -3 -c "import sys; assert sys.version_info >= (3,9)" >nul 2>nul
    if not errorlevel 1 (
        py -3 -X utf8 -u "%~dp0live.py"
        goto done
    )
)
where.exe python >nul 2>nul
if not errorlevel 1 (
    python -c "import sys; assert sys.version_info >= (3,9)" >nul 2>nul
    if not errorlevel 1 (
        python -X utf8 -u "%~dp0live.py"
        goto done
    )
)
where.exe uv >nul 2>nul
if not errorlevel 1 (
    uv run --no-project --python 3.12 "%~dp0live.py"
    goto done
)
echo 请先安装 Python 3.9+ 或 uv（winget install --id=astral-sh.uv -e）。
:done
if errorlevel 1 pause
