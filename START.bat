@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   MAINTiDOC - demarrage manuel
echo ============================================
echo.

echo [1/2] Demarrage de Ollama (modele local)...
start "Ollama" "C:\Users\hp probook\AppData\Local\Programs\Ollama\ollama.exe" serve
timeout /t 5 /nobreak >nul

echo [2/2] Demarrage de l'interface Streamlit...
start "MAINTiDOC" cmd /k "python -m streamlit run app.py --server.port 8501"

echo.
echo Termine. Ouvrez http://localhost:8501 dans votre navigateur.
echo (Le modele local est qwen3:1.7b - deja installe.)
echo.
pause
