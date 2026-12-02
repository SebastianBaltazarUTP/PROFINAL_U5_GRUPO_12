@echo off
REM TermoRack - inicia todo con Docker (doble clic)
cd /d "%~dp0"
if not exist logs mkdir logs
echo ============================================================
echo  TermoRack - Proyecto Final Grupo 12
echo ============================================================
docker info >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Docker Desktop no esta corriendo.
  echo Abre Docker Desktop, espera a que diga "Engine running" y vuelve a ejecutar este archivo.
  echo [ERROR] Docker Desktop no esta corriendo > logs\iniciar.log
  pause
  exit /b 1
)
if not exist .env (
  copy .env.example .env >nul
  echo Se creo el archivo .env. Para usar OpenAI, pega tu key en OPENAI_API_KEY.
)
echo Construyendo y levantando los contenedores...
echo La primera vez puede tardar de 3 a 6 minutos. No cierres esta ventana.
docker compose up -d --build > logs\iniciar.log 2>&1
if errorlevel 1 (
  type logs\iniciar.log
  echo.
  echo [ERROR] No se pudo levantar el sistema. El detalle quedo en logs\iniciar.log
  pause
  exit /b 1
)
echo Esperando a que la API este lista...
timeout /t 25 /nobreak >nul
docker compose ps > logs\estado.log 2>&1
docker compose logs --tail 40 >> logs\estado.log 2>&1
type logs\estado.log
start "" http://localhost:5050
echo.
echo ============================================================
echo  LISTO
echo  Panel + asistente IA:  http://localhost:5050
echo  API (Unity):           http://localhost:8000/api/racks
echo  Panel EMQX:            http://localhost:18084
echo  Para apagar: doble clic en detener_termorack.bat
echo ============================================================
pause
