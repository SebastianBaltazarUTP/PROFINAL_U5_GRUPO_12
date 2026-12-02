"""
Esquemas de las herramientas (function calling de OpenAI).

Tres herramientas son nuevas y consultan el sistema IoT; dos se reutilizan de
la TA2 (crear_ticket_en_jira y la agenda de Google Calendar, ahora orientada a
mantenimiento de la sala).
"""

RACKS = ["rack-01", "rack-02", "rack-03"]

HERRAMIENTAS = [
    {
        "type": "function",
        "function": {
            "name": "obtener_estado_sala",
            "description": (
                "Devuelve el estado ACTUAL de todos los racks de la sala de servidores: temperatura (°C), "
                "humedad (%), estado (normal, en_riesgo, alerta, critico, sin_datos), tendencia, "
                "minutos estimados para superar 27 °C y 32 °C, e incidente abierto si lo hay. "
                "Úsala antes de responder cualquier pregunta sobre la situación actual."
            ),
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "obtener_historial_rack",
            "description": (
                "Devuelve el resumen (mínima, máxima, promedio, minutos fuera de rango) y una muestra de "
                "lecturas de un rack en los últimos N minutos. Úsala para preguntas sobre el pasado o tendencias."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "rack_id": {"type": "string", "enum": RACKS,
                                "description": "rack-01 (Servidores web), rack-02 (Base de datos), rack-03 (Almacenamiento)"},
                    "minutos": {"type": "integer", "description": "Ventana de tiempo hacia atrás, de 1 a 1440. Por defecto 30."},
                },
                "required": ["rack_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "listar_incidentes",
            "description": (
                "Lista los incidentes térmicos registrados automáticamente por el sistema (cuando un rack sale "
                "del rango recomendado), con inicio, fin, duración, temperatura máxima, nivel y ticket asociado."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "estado": {"type": "string", "enum": ["abierto", "cerrado", "todos"],
                               "description": "Filtro por estado. Por defecto 'abierto'."},
                    "limite": {"type": "integer", "description": "Máximo de incidentes a devolver (1 a 50)."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "crear_ticket_en_jira",
            "description": (
                "Crea un ticket en Jira (proyecto INFRA) para que el equipo de infraestructura atienda un "
                "incidente térmico, y lo vincula al incidente. Reutilizada de la TA2."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "proyecto_key": {"type": "string", "description": "Clave del proyecto en Jira. Usar INFRA."},
                    "titulo": {"type": "string", "description": "Título corto: rack, problema y temperatura máxima."},
                    "descripcion": {"type": "string",
                                    "description": "Detalle con datos reales: inicio, temperatura, tendencia, causa probable y acciones sugeridas."},
                    "prioridad": {"type": "string", "enum": ["Baja", "Media", "Alta", "Urgente"],
                                  "description": "critico=Urgente, alerta=Alta, en_riesgo=Media."},
                    "rack_id": {"type": "string", "enum": RACKS},
                    "incidente_id": {"type": "integer", "description": "ID del incidente a vincular, si existe."},
                },
                "required": ["proyecto_key", "titulo", "descripcion", "prioridad", "rack_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "agendar_mantenimiento",
            "description": (
                "Crea un evento TENTATIVO en Google Calendar para una revisión o mantenimiento de la sala. "
                "No envía invitaciones hasta que un humano lo confirme. Reutilizada de la TA2."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "titulo": {"type": "string", "description": "Título del mantenimiento."},
                    "fecha_sugerida": {"type": "string", "description": "Fecha en formato AAAA-MM-DD (hoy o posterior)."},
                    "duracion_minutos": {"type": "integer", "description": "Duración en minutos. Por defecto 60."},
                    "responsables": {"type": "array", "items": {"type": "string"},
                                     "description": "Correos de los responsables. Por defecto noc@grupo12.pe."},
                    "agenda": {"type": "string", "description": "Puntos a revisar."},
                },
                "required": ["titulo", "fecha_sugerida"],
            },
        },
    },
]

ESQUEMAS_POR_NOMBRE = {h["function"]["name"]: h["function"] for h in HERRAMIENTAS}
