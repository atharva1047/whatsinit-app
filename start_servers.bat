@echo off
echo Starting WhatsInit Backend and Frontend Servers...
start "WhatsInit Backend" cmd /k "python -m backend.main"
timeout /t 2 /nobreak >nul
start "WhatsInit Frontend" cmd /k "python -m streamlit run app.py"
echo Servers started successfully! Please check the new terminal windows.
