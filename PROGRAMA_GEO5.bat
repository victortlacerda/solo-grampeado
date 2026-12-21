@echo off
rem Abre o programa do solo grampeado no GEO5 2024 (interface no navegador).
cd /d "%~dp0"
set PY=python
where python >nul 2>nul || set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
set PYTHONIOENCODING=utf-8
title Solo grampeado - GEO5 (deixe esta janela aberta)
%PY% programa_geo5.py %*
if errorlevel 1 pause
