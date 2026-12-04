@echo off
chcp 65001 >nul
echo ============================================
echo   MAINTiDOC - arret manuel
echo ============================================
echo.

echo Arret de Streamlit (port 8501)...
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":8501" ^| findstr "LISTENING"') do (
    taskkill /PID %%p /F >nul 2>&1
)

echo Arret de Ollama...
taskkill /IM "ollama.exe" /F >nul 2>&1
taskkill /IM "ollama app.exe" /F >nul 2>&1

timeout /t 2 /nobreak >nul
echo.
echo Serveurs arretes.
echo.
pause
