# TermoRack · Monitoreo inteligente de la sala de servidores

Proyecto Final de Herramientas de Desarrollo Profesional TIC (UTP) · Grupo 12 · Sección 42380

TermoRack vigila en tiempo real la temperatura de los racks de una sala de servidores, avisa **antes** de que salgan de rango, abre incidentes de forma automática y permite consultar todo a un asistente de IA (OpenAI) o recorrer la sala en realidad virtual (Unity + Meta XR).

Integra las piezas que el grupo ya construyó en el curso:

| Eje del curso | Pieza reutilizada | Qué se agregó |
| --- | --- | --- |
| IoT | Nodo MQTT + EMQX de la **TA3** | 3 racks, escenarios de falla, API que guarda y evalúa las lecturas |
| IA generativa (API de OpenAI) | Asistente con function calling de la **TA1-TA2** | Migrado de Gemini a OpenAI, herramientas que consultan el IoT en vivo |
| VR / Metaverso | Proyecto Unity + Meta XR de la **TA5** | Sala de racks con paneles y luces que cambian con los datos reales |
| CI/CD con contenedores | Docker de la TA3 | 4 servicios en Docker Compose + pipeline de GitHub Actions |
| RPA (opcional) | n8n de la **TA4** | Webhook de incidentes listo para un flujo de alertas |

## Arquitectura

```
 Nodo IoT (3 racks) --MQTT--> EMQX --MQTT--> API (Flask + SQLite) --REST--> Panel web + Asistente IA --> OpenAI
   [sensores]                [emqx]          [api]  reglas ASHRAE           [asistente]
                                               |    incidentes
                                               +--REST--> Unity VR (Meta XR Simulator / Quest)
                                               +--webhook (opcional)--> n8n
 GitHub Actions: lint + pruebas + integración con Docker Compose + publicación de imágenes en GHCR
```

**Reglas (ASHRAE, equipos clase A1):** normal 18–27 °C · alerta fuera del recomendado · crítico fuera del permitido (15–32 °C). **En riesgo** = todavía en rango, pero la tendencia de los últimos 2 minutos indica que pasará los 27 °C en 10 minutos o menos.

## Requisitos

- Docker Desktop (en Windows con WSL2), Git.
- Opcional: Python 3.10+ (para el plan B sin Docker y para correr las pruebas).
- Opcional: API key de OpenAI con saldo. **Sin key, el asistente funciona en modo simulado.**
- Para VR: Unity 2022.3 con el proyecto `VR_TA5` (Meta XR SDK y Meta XR Simulator).

## Cómo ejecutarlo (con Docker)

**En Windows, lo más fácil:** con Docker Desktop abierto, doble clic en `iniciar_termorack.bat`. Crea el `.env` si falta, levanta todo y abre el panel. Para apagar: `detener_termorack.bat`. Logs en vivo: `ver_logs.bat`.

Por consola:

```bash
cp .env.example .env        # en Windows: copy .env.example .env
# (opcional) pegar la API key en OPENAI_API_KEY dentro de .env
docker compose up -d --build
```

| Qué | Dónde |
| --- | --- |
| Panel web + asistente de IA | http://localhost:5050 |
| API (la usa Unity) | http://localhost:8000/api/racks |
| Panel de EMQX | http://localhost:18084 (admin / Grupo12_Admin2026) |

Ver los logs del nodo IoT: `docker compose logs -f sensores`. Detener: `docker compose down`.

El broker de TermoRack usa los puertos 1884 (MQTT, para MQTTX) y 18084 (panel) en tu PC, distintos a los de la TA3, así que ambos pueden estar encendidos a la vez.

Los usuarios MQTT se crean solos al iniciar EMQX desde `emqx/auth-bootstrap.csv` (en la TA3 se creaban a mano). Son credenciales de laboratorio; en producción irían en un gestor de secretos y con TLS.

## Plan B: sin Docker

Si Docker falla el día de la demo, todo corre en un solo proceso (sin MQTT, mismo simulador y misma API):

```bash
pip install -r api/requirements.txt -r asistente/requirements.txt
python demo_sin_docker.py
```

## Guion de la demo (5 minutos)

1. Panel en http://localhost:5050 con los 3 racks en **Normal**. Mostrar Unity con la sala en verde.
2. Botón **Falla del aire acondicionado** (o tecla F7 en Unity). En ~20 s los racks pasan a **En riesgo** con la predicción "llegaría a 27 °C en ~X min", antes de salir de rango.
3. Al pasar 27 °C se abren incidentes solos; a los 32 °C pasan a **Crítico** y en Unity las luces parpadean en rojo.
4. En el chat: "¿Qué rack está en riesgo y por qué?", "Crea un ticket para el incidente", y luego el botón **Informe IA** de un incidente.
5. Botón **Operación normal** (F6): la sala se enfría y los incidentes se cierran solos.
6. Mostrar en GitHub la pestaña **Actions** con el pipeline en verde.

## Asistente de IA y prompt engineering

- `asistente/system_prompt.py`: rol, contexto técnico (ASHRAE), objetivos, reglas cuantificadas y formato fijo de respuestas e informes.
- `asistente/herramientas/`: 5 herramientas. Tres consultan el IoT (`obtener_estado_sala`, `obtener_historial_rack`, `listar_incidentes`) y dos se reutilizan de la TA2 (`crear_ticket_en_jira`, `agendar_mantenimiento`).
- Controles en código, no solo en el prompt: validación de argumentos contra el esquema, no duplicar tickets, no agendar en fechas pasadas.
- `MODO_IA=auto`: usa OpenAI y, si falla (sin saldo o sin internet), responde en modo simulado para que la demo no se caiga.
- Modelo por defecto `gpt-4o-mini` (se cambia con `OPENAI_MODEL`).
- **Alternativa gratuita (Gemini):** el asistente usa la librería de OpenAI, así que funciona con la API compatible de Gemini. En `.env`:

  ```
  OPENAI_API_KEY=<key de Google AI Studio>
  OPENAI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
  OPENAI_MODEL=gemini-3.1-flash-lite
  ```

  Si Google responde `503 high demand`, el asistente contesta en modo simulado y lo indica en el chat.

## Unity (VR)

Ver [`unity/LEEME_UNITY.md`](unity/LEEME_UNITY.md). En resumen: copiar `unity/Assets/TermoRack` al proyecto `VR_TA5`, usar el menú **TermoRack > Crear sala de servidores** y darle Play con la API corriendo.

## CI/CD

`.github/workflows/ci-cd.yml` se ejecuta en cada push y pull request:

1. **Calidad:** `ruff` + `pytest` de los 3 servicios (36 pruebas).
2. **Integración:** levanta el stack con Docker Compose, verifica que lleguen lecturas de los 3 racks por MQTT, que el broker rechace conexiones anónimas, que el cambio de escenario funcione y que el asistente responda.
3. **Publicación (solo en `main`):** sube `termorack-sensores`, `termorack-api` y `termorack-asistente` a GitHub Container Registry con la etiqueta del commit.

No necesita secretos: el pipeline usa el modo simulado de la IA.

## Pruebas locales

```bash
pip install -r api/requirements.txt -r asistente/requirements.txt -r api/requirements-dev.txt
cd sensores && pytest -q tests && cd ../api && pytest -q tests && cd ../asistente && pytest -q tests
```

## Estructura

```
sensores/    Nodo IoT (TA3 evolucionado): simulacion.py, nodo_sala.py
api/         API Flask: reglas.py (ASHRAE + tendencia), servicio.py (incidentes), web.py (REST)
asistente/   Panel web + asistente (TA1-TA2 migrado a OpenAI)
emqx/        Usuarios del broker
unity/       Scripts C# para la escena VR
.github/     Pipeline CI/CD
```

## Problemas comunes

- **EMQX no arranca:** revisar `docker compose logs emqx`. Si la versión de EMQX no acepta la creación automática de usuarios, borrar las líneas `EMQX_AUTHENTICATION__1__BOOTSTRAP_*` del compose y crear los usuarios en el panel como en la TA3.
- **El asistente dice "modo simulado":** falta `OPENAI_API_KEY` en `.env`, la key no tiene saldo o no hay internet. Después de editar `.env`: `docker compose up -d`.
- **Unity muestra "SIN CONEXION":** la API no está corriendo o la URL del componente `TermoRackApiClient` no es correcta.
