@echo off
setlocal
chcp 65001 >nul
title CouchSub - TV Display Check
cd /d "%~dp0"
where.exe py >nul 2>nul
if not errorlevel 1 (
    py -3 -X utf8 -c "import bridge, pathlib; bridge.get_local(18766); pathlib.Path('check-tv.flag').touch()"
    goto check
)
where.exe python >nul 2>nul
if not errorlevel 1 (
    python -X utf8 -c "import bridge, pathlib; bridge.get_local(18766); pathlib.Path('check-tv.flag').touch()"
    goto check
)
where.exe uv >nul 2>nul
if not errorlevel 1 (
    uv run --no-project --python 3.12 -c "import bridge, pathlib; bridge.get_local(18766); pathlib.Path('check-tv.flag').touch()"
    goto check
)
echo 未找到 Python 或 uv。
pause
exit /b 1
:check
if errorlevel 1 (
    echo 请先运行 02-Live.cmd，等待电脑控制页打开后再试。
    pause
    exit /b 1
)
echo 已发送 12 秒显示测试，请查看电视左上角。
timeout /t 12 >nul
