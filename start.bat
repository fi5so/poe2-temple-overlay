@echo off
cd /d "%~dp0"
where python >nul 2>nul || (echo Python 3.10+ is required: https://www.python.org/downloads/ & pause & exit /b 1)
python -c "import PIL, numpy, win32gui, win32job" 2>nul || python -m pip install --user -r requirements.txt || (pause & exit /b 1)
start "" pythonw temple.py
