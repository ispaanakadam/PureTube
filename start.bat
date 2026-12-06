@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [PureTube] Ilk kurulum yapiliyor: Python kontrol ediliyor...
    set "PY_CMD="
    python --version >nul 2>&1 && set "PY_CMD=python"
    if not defined PY_CMD (
        py -3 --version >nul 2>&1 && set "PY_CMD=py -3"
    )
    if not defined PY_CMD (
        echo [HATA] Python 3 bulunamadi! Lutfen https://www.python.org/downloads/ adresinden Python kurun.
        pause
        exit /b 1
    )

    echo [PureTube] Sanal ortam (.venv) olusturuluyor...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [HATA] .venv olusturulamadi!
        pause
        exit /b 1
    )

    echo [PureTube] Gerekli kutuphaneler yukleniyor (requirements.txt)...
    .\.venv\Scripts\python.exe -m pip install --upgrade pip
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [HATA] Kutuphaneler yuklenemedi! Internet baglantinizi kontrol edin.
        pause
        exit /b 1
    )
    echo.
)

netstat -ano | findstr ":8000 " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo [PureTube] Sunucu zaten 8000 portunda calisiyor! Tarayici aciliyor...
    start "" http://127.0.0.1:8000
    pause
    exit /b 0
)

echo PureTube (PC + Mobil Tek Sunucu) baslatiliyor...
echo.
echo   Bilgisayar : http://127.0.0.1:8000
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /c:"IPv4"') do echo   Mobil (Wi-Fi): http:%%a:8000
echo.
start "" /b cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
