@echo off
echo ============================================
echo  Claude Load Watcher – Windows Setup
echo ============================================
echo.

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found. Install from https://python.org
    pause
    exit /b 1
)

echo [1/3] Installing Python dependencies...
pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: pip install failed. See above.
    pause
    exit /b 1
)

echo.
echo [2/3] Creating default config (if not present)...
if not exist config.json (
    python -c "import config; config.save(config.load()); print('  config.json created.')"
)

echo.
echo [3/3] Done!
echo.
echo  To start the app:    python main.py
echo  To run at startup:   copy the shortcut or add to Task Scheduler.
echo.
echo  Open the tray icon and go to Settings to add your Anthropic API key.
echo.
pause
