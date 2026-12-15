@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0"
set "ROOTN=%ROOT:~0,-1%"
set "WORK=%TEMP%\VidCatch-build"
set "TOOLS=%WORK%\tools"
set "OUT=%USERPROFILE%\VidCatch-app"
set "VER=1.2.0"

echo ==============================================
echo   Tao bo cai dat VidCatch-Setup.exe
echo   (file tam nam o o C:, ket qua o %OUT%)
echo ==============================================

where python >nul 2>nul
if errorlevel 1 (
  echo [!] Chua co Python. Tai tai https://www.python.org/downloads/ va tick "Add python.exe to PATH".
  goto :fail
)

rem --- don rac lan build loi truoc trong thu muc code
if exist "%ROOT%app\build" rmdir /s /q "%ROOT%app\build"
if exist "%ROOT%app\dist" rmdir /s /q "%ROOT%app\dist"
if exist "%ROOT%app\VidCatch.spec" del /q "%ROOT%app\VidCatch.spec"
if exist "%WORK%" rmdir /s /q "%WORK%"
mkdir "%WORK%" "%TOOLS%" 2>nul
if not exist "%OUT%" mkdir "%OUT%"

echo.
echo [1/4] Cai thu vien Python...
python -m pip install --disable-pip-version-check -q -r "%ROOT%app\requirements.txt" || goto :fail

echo [2/4] Dong goi VidCatch.exe...
python -m PyInstaller --noconfirm --clean --onefile --windowed --log-level WARN ^
  --name VidCatch ^
  --icon "%ROOT%app\assets\icon.ico" ^
  --add-data "%ROOT%app\assets;assets" ^
  --hidden-import pystray._win32 ^
  --workpath "%WORK%\work" ^
  --specpath "%WORK%" ^
  --distpath "%WORK%\dist" ^
  "%ROOT%app\main.py" || goto :fail

echo [3/4] Tai yt-dlp va ffmpeg (khoang 150 MB)...
curl -L --fail -s -S -o "%TOOLS%\yt-dlp.exe" https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe || goto :fail
curl -L --fail -s -S -o "%WORK%\ffmpeg.zip" https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip || goto :fail
mkdir "%WORK%\ffx" 2>nul
tar -xf "%WORK%\ffmpeg.zip" -C "%WORK%\ffx" || goto :fail
for /r "%WORK%\ffx" %%f in (ffmpeg.exe ffprobe.exe) do if exist "%%f" copy /y "%%f" "%TOOLS%\" >nul
if not exist "%TOOLS%\ffmpeg.exe" (
  echo [X] Khong tim thay ffmpeg.exe trong file tai ve.
  goto :fail
)

echo [4/4] Tao bo cai dat...
call :findiscc
if not defined ISCC (
  echo     Chua co Inno Setup - dang cai tu dong...
  winget install --id JRSoftware.InnoSetup -e --silent --scope user --accept-package-agreements --accept-source-agreements >nul 2>nul
  call :findiscc
)
if not defined ISCC (
  curl -L --fail -s -S -o "%WORK%\innosetup.exe" https://jrsoftware.org/download.php/is.exe
  if exist "%WORK%\innosetup.exe" "%WORK%\innosetup.exe" /VERYSILENT /SUPPRESSMSGBOXES /CURRENTUSER /NORESTART
  call :findiscc
)
if not defined ISCC (
  echo [X] Khong cai duoc Inno Setup. Tai thu cong tai https://jrsoftware.org/isdl.php roi chay lai file nay.
  goto :fail
)

"%ISCC%" /Q /DAppVersion=%VER% /DRoot="%ROOTN%" /DSrcExe="%WORK%\dist\VidCatch.exe" /DToolsDir="%TOOLS%" /DOutDir="%OUT%" "%ROOT%installer\VidCatch.iss" || goto :fail
copy /y "%WORK%\dist\VidCatch.exe" "%OUT%\VidCatch.exe" >nul

rem thu chep vao thu muc code (bo qua neu o day)
if not exist "%ROOT%dist" mkdir "%ROOT%dist" 2>nul
copy /y "%OUT%\VidCatch-Setup-%VER%.exe" "%ROOT%dist\" >nul 2>nul
if errorlevel 1 (set "COPIED=0") else (set "COPIED=1")

rmdir /s /q "%WORK%" 2>nul

echo.
echo ==============================================
echo [OK] XONG!
echo   Bo cai dat : %OUT%\VidCatch-Setup-%VER%.exe
echo   App le     : %OUT%\VidCatch.exe
if "%COPIED%"=="1" echo   Ban sao    : %ROOT%dist\VidCatch-Setup-%VER%.exe
if "%COPIED%"=="0" echo   [!] O chua thu muc code da day nen khong chep ban sao vao do.
echo ==============================================
explorer "%OUT%"
if not "%~1"=="/nopause" pause
exit /b 0

:findiscc
set "ISCC="
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 7\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 7\ISCC.exe"
exit /b 0

:fail
echo.
echo [X] Loi - xem thong bao phia tren.
if not "%~1"=="/nopause" pause
exit /b 1
