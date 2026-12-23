@echo off
REM Chay app voi quyen quan tri (can cho do FPS bang PresentMon va don file tam cua Windows).
cd /d "%~dp0"
if not exist .venv\da_cai.txt (
    echo Hay chay run.bat mot lan truoc de cai thu vien.
    pause
    goto :eof
)
powershell -NoProfile -Command "Start-Process -FilePath '%~dp0.venv\Scripts\pythonw.exe' -ArgumentList '-m','game_perf' -WorkingDirectory '%~dp0src' -Verb RunAs"
