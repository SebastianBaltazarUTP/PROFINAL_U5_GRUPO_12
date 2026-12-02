@echo off
REM TermoRack - muestra los logs en vivo (cerrar con Ctrl + C)
cd /d "%~dp0"
docker compose logs -f --tail 50
