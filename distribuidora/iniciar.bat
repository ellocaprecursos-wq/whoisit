@echo off
cd /d "%~dp0"
where py >nul 2>nul && (py -3 app.py %* & goto fim)
where python >nul 2>nul && (python app.py %* & goto fim)
echo Python nao encontrado. Instale em https://www.python.org/downloads/ e marque "Add python.exe to PATH".
:fim
pause
