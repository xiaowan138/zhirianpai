@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================
echo   Class Duty Manager - Build Script
echo   1) PyInstaller  -> dist\值日安排.exe
echo   2) Inno Setup   -> dist\值日安排_安装包_v1.4.1.exe
echo ============================================

echo.
echo [1/4] Checking dependencies...
python -m pip install --upgrade PySide6 pyinstaller
if errorlevel 1 goto :error

echo.
echo [2/4] Generating application icon...
python tools\make_icon.py
if errorlevel 1 goto :error

echo.
echo [3/4] Packaging exe with PyInstaller (1-2 minutes)...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "值日安排" ^
  --icon "app/assets/app.ico" ^
  --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.QtQuickWidgets ^
  --exclude-module PySide6.QtOpenGL ^
  --exclude-module PySide6.QtOpenGLWidgets ^
  --exclude-module PySide6.QtSql ^
  --exclude-module PySide6.QtTest ^
  --exclude-module PySide6.QtPdf ^
  --exclude-module PySide6.QtDBus ^
  --exclude-module tkinter ^
  main.py
if errorlevel 1 goto :error

echo.
echo [4/4] Building installer with Inno Setup...
python tools\build_installer.py
if errorlevel 1 goto :installer_missing

echo.
echo ============================================
echo  Done. Files in dist\ :
dir /b dist\*.exe
echo ============================================
pause
exit /b 0

:installer_missing
echo.
echo PyInstaller OK, but Inno Setup step failed.
echo Install it with:  winget install JRSoftware.InnoSetup -e --silent
pause
exit /b 1

:error
echo.
echo Build FAILED. Check the messages above.
pause
exit /b 1
