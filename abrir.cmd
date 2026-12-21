@echo off
rem Abre o VnZ Edits Postador: liga o servidor local e abre o navegador. Feche esta janela pra desligar.
title VnZ Edits
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Criando o ambiente do app pela primeira vez...
  py -3.12 -m venv .venv || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo Nao achei o Python 3.12. Instale em python.org e abra o abrir.cmd de novo.
  goto falhou
)
rem Instala de novo se a ultima instalacao falhou ou se o requirements.txt mudou.
fc /b "requirements.txt" ".venv\requisitos-instalados.txt" >nul 2>&1
if errorlevel 1 (
  echo Instalando o que o app precisa...
  ".venv\Scripts\python.exe" -m pip install -q -r requirements.txt || goto falhou_pip
  copy /y "requirements.txt" ".venv\requisitos-instalados.txt" >nul
)
if not exist ".env" copy ".env.example" ".env" >nul
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8766"
".venv\Scripts\python.exe" -m vnz_edits
goto :eof

:falhou_pip
echo.
echo A instalacao falhou (sem internet?). Abra o abrir.cmd de novo pra tentar outra vez.
:falhou
pause
