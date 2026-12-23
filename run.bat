@echo off
REM Chay app Hieu suat game tren Windows.
REM Lan dau: tao moi truong rieng (.venv) va cai thu vien. Nhung lan sau chay ngay.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    python -m venv .venv || goto :nopython
)
if not exist .venv\da_cai.txt (
    echo Dang cai thu vien lan dau, vui long doi 1-2 phut...
    .venv\Scripts\python -m pip install -r requirements.txt || goto :failed
    echo ok> .venv\da_cai.txt
)
cd src
start "" ..\.venv\Scripts\pythonw.exe -m game_perf %*
goto :end
:nopython
echo Khong tim thay Python. Hay cai Python 3.11 tro len tu python.org (tick "Add python.exe to PATH").
pause
goto :end
:failed
echo Cai thu vien that bai. Kiem tra mang roi chay lai.
pause
:end
