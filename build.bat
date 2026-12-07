@echo off
rem Builds dist\NyxRec\NyxRec.exe (folder build: starts instantly, no unpack step)
python -m pip install -r requirements.txt || exit /b 1
python -m PyInstaller --noconsole --noconfirm --name NyxRec --icon icon.ico ^
  --collect-data imageio_ffmpeg --collect-all soundcard ^
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.QtQml --exclude-module PySide6.QtPdf --exclude-module PySide6.Qt3DCore ^
  nyxrec.py || exit /b 1
rmdir /s /q build 2>nul
echo.
echo Done. Run dist\NyxRec\NyxRec.exe
