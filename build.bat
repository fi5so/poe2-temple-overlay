@echo off
cd /d "%~dp0"
python -m venv build\env || (pause & exit /b 1)
build\env\Scripts\python -m pip install -q -r requirements.txt pyinstaller || (pause & exit /b 1)
build\env\Scripts\pyinstaller --noconfirm --onefile --windowed --name TempleOverlay --icon "%~dp0icon.ico" --specpath build --workpath build --distpath dist --add-data "%~dp0bridge.js;." --add-data "%~dp0config.json;." --add-data "%~dp0icon.ico;." temple.py
