@echo off
REM Gera o executavel do {{NOME}} no Windows. Rode dentro da pasta do projeto.
python -m pip install -r requirements.txt pyinstaller
python -m agfsdev.build --entrada main.py --nome {{PACOTE}} --versao 1.0.0 --uma-pasta
if errorlevel 1 exit /b 1
echo.
echo Para criar o instalador, abra installer\instalador.iss no Inno Setup e clique em Compilar.
