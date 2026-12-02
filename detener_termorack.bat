@echo off
REM TermoRack - apaga los contenedores (los datos se conservan)
cd /d "%~dp0"
docker compose down
echo Sistema detenido.
pause
