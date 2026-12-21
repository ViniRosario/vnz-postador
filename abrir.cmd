@echo off
rem Abre o VnZ Edits Postador: liga o servidor local e abre o navegador. Feche esta janela pra desligar.
title VnZ Edits
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Instalando o app pela primeira vez...
  py -3.12 -m venv .venv || python -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt
)
if not exist ".env" copy ".env.example" ".env" >nul
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8766"
".venv\Scripts\python.exe" -m vnz_edits
