@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0"
cd /d "%ROOT%app"

echo ==============================================
echo   Build VidCatch.exe
echo ==============================================

where python >nul 2>nul
if errorlevel 1 (
  echo [!] Chua co Python. Tai tai https://www.python.org/downloads/ va tick "Add python.exe to PATH".
  pause
  exit /b 1
)

rem Don rac cua lan build loi truoc (neu co)
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist VidCatch.spec del /q VidCatch.spec

rem Build tren o C: (thu muc TEMP) de khong phu thuoc dung luong o chua code
set "WORK=%TEMP%\VidCatch-build"
set "OUT=%USERPROFILE%\VidCatch-app"
if exist "%WORK%" rmdir /s /q "%WORK%"
if not exist "%OUT%" mkdir "%OUT%"

python -m pip install --upgrade pip
python -m pip install -r requirements.txt || goto :err

python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name VidCatch ^
  --icon "%ROOT%app\assets\icon.ico" ^
  --add-data "%ROOT%app\assets;assets" ^
  --hidden-import pystray._win32 ^
  --workpath "%WORK%\work" ^
  --specpath "%WORK%" ^
  --distpath "%OUT%" ^
  "%ROOT%app\main.py" || goto :err

if exist "%WORK%" rmdir /s /q "%WORK%"

echo.
echo [OK] Da tao file app: %OUT%\VidCatch.exe

rem Thu chep them 1 ban vao thu muc code (neu o con cho trong)
if not exist "%ROOT%dist" mkdir "%ROOT%dist" 2>nul
copy /y "%OUT%\VidCatch.exe" "%ROOT%dist\VidCatch.exe" >nul 2>nul
if errorlevel 1 (
  echo [!] O chua thu muc code da day, khong chep duoc vao "%ROOT%dist".
  echo     Dung file o: %OUT%\VidCatch.exe
) else (
  echo [OK] Da chep them vao: %ROOT%dist\VidCatch.exe
)

echo.
echo Lan dau chay, app se hoi tai yt-dlp va ffmpeg - bam Yes.
explorer "%OUT%"
pause
exit /b 0

:err
echo [X] Build loi. Xem thong bao phia tren.
pause
exit /b 1
