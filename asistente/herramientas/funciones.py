"""
Implementación de las herramientas que ejecuta el asistente cuando el Run entra
en `requires_action`.

- Las de consulta llaman a la API real de TermoRack (datos IoT en vivo).
- Jira y Calendar siguen simulados como en la TA2 (IDs ficticios), pero el
  ticket sí queda vinculado al incidente real en la API.
- Las validaciones críticas están en código, no solo en el prompt.
"""

from __future__ import annotations

import itertools
import uuid
from datetime import date, datetime
from typing import Any

from cliente_api import ClienteTermoRack, ErrorAPI
from herramientas.esquemas import ESQUEMAS_POR_NOMBRE

_TIPOS = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def validar_argumentos(nombre: str, args: dict) -> list[str]:
    """Valida los argumentos propuestos por el modelo contra el esquema (control de alucinaciones, TA2)."""
    params = ESQUEMAS_POR_NOMBRE[nombre]["parameters"]
    props = params.get("properties", {})
    errores = []
    for requerido in params.get("required", []):
        valor = args.get(requerido)
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            errores.append(f"falta el parámetro obligatorio '{requerido}'")
    for clave, valor in list(args.items()):
        if clave not in props:
            errores.append(f"parámetro desconocido '{clave}'")
            continue
        definicion = props[clave]
        if definicion.get("type") == "integer" and isinstance(valor, float) and valor.is_integer():
            args[clave] = valor = int(valor)
        tipo = _TIPOS.get(definicion.get("type", ""), object)
        if not isinstance(valor, tipo) or (tipo is int and isinstance(valor, bool)):
            errores.append(f"'{clave}' debería ser de tipo {definicion.get('type')}")
        elif "enum" in definicion and valor not in definicion["enum"]:
            errores.append(f"'{clave}'='{valor}' no es válido; opciones: {definicion['enum']}")
    return errores


class Herramientas:
    def __init__(self, cliente: ClienteTermoRack):
        self.cliente = cliente
        self._contador_tickets = itertools.count(140)
        self.eventos_calendario: list[dict] = []

    def ejecutar(self, nombre: str, args: dict[str, Any]) -> dict:
        if nombre not in ESQUEMAS_POR_NOMBRE:
            return {"ok": False, "error": f"La herramienta '{nombre}' no existe"}
        args = dict(args or {})
        errores = validar_argumentos(nombre, args)
        if errores:
            return {"ok": False, "error": "Argumentos inválidos: " + "; ".join(errores)}
        try:
            return getattr(self, nombre)(**args)
        except ErrorAPI as error:
            return {"ok": False, "error": str(error)}

    # ----------------------------------------------------------- consultas IoT
    def obtener_estado_sala(self) -> dict:
        sala = self.cliente.get("/api/racks")
        campos = ("rack_id", "nombre", "estado", "temperatura", "humedad", "tendencia", "pendiente_c_min",
                  "minutos_para_alerta", "minutos_para_critico", "ultima_lectura", "incidente_abierto")
        return {
            "ok": True,
            "estado_general": sala.get("estado_general"),
            "escenario_simulado": sala.get("modo_simulacion"),
            "consultado": sala.get("actualizado"),
            "racks": [{c: r.get(c) for c in campos} for r in sala.get("racks", [])],
        }

    def obtener_historial_rack(self, rack_id: str, minutos: int = 30) -> dict:
        minutos = max(1, min(int(minutos), 1440))
        datos = self.cliente.get(f"/api/racks/{rack_id}/historial?minutos={minutos}&max_puntos=12")
        return {"ok": True, **datos}

    def listar_incidentes(self, estado: str = "abierto", limite: int = 10) -> dict:
        limite = max(1, min(int(limite), 50))
        datos = self.cliente.get(f"/api/incidentes?estado={estado}&limite={limite}")
        return {"ok": True, **datos}

    # ------------------------------------------- acciones (reutilizadas de TA2)
    def crear_ticket_en_jira(self, proyecto_key: str, titulo: str, descripcion: str, prioridad: str,
                             rack_id: str, incidente_id: int | None = None) -> dict:
        # Si no indicó incidente, buscar el abierto de ese rack
        if incidente_id is None:
            abiertos = self.cliente.get("/api/incidentes?estado=abierto&limite=50").get("incidentes", [])
            del_rack = [i for i in abiertos if i["rack_id"] == rack_id]
            incidente_id = del_rack[0]["id"] if del_rack else None

        if incidente_id is not None:
            incidente = self.cliente.get(f"/api/incidentes/{incidente_id}")
            if incidente.get("ticket_id"):   # regla en código: no duplicar tickets
                return {"ok": False, "error": f"El incidente #{incidente_id} ya tiene el ticket "
                                              f"{incidente['ticket_id']}; no se creó otro."}

        ticket_id = f"{proyecto_key.strip().upper()}-{next(self._contador_tickets)}"
        if incidente_id is not None:
            self.cliente.post(f"/api/incidentes/{incidente_id}/ticket", {"ticket_id": ticket_id})
        print(f"    [JIRA] Ticket {ticket_id} ({prioridad}) - {titulo}", flush=True)
        return {
            "ok": True,
            "ticket_id": ticket_id,
            "url": f"https://grupo12.atlassian.net/browse/{ticket_id}",
            "estado": "Por hacer",
            "prioridad": prioridad,
            "incidente_vinculado": incidente_id,
            "nota": "Integración simulada (como en la TA2): el ID es ficticio, el vínculo con el incidente es real.",
        }

    def agendar_mantenimiento(self, titulo: str, fecha_sugerida: str, duracion_minutos: int = 60,
                              responsables: list[str] | None = None, agenda: str = "") -> dict:
        try:
            fecha = datetime.strptime(fecha_sugerida, "%Y-%m-%d").date()
        except ValueError:
            return {"ok": False, "error": f"fecha_sugerida '{fecha_sugerida}' no tiene formato AAAA-MM-DD"}
        if fecha < date.today():
            return {"ok": False, "error": "No se puede agendar un mantenimiento en una fecha pasada"}
        evento = {
            "evento_id": uuid.uuid4().hex[:10],
            "titulo": titulo,
            "fecha": fecha.isoformat(),
            "duracion_minutos": int(duracion_minutos),
            "responsables": responsables or ["noc@grupo12.pe"],
            "agenda": agenda,
            "estado": "TENTATIVO - pendiente de confirmación humana (no se enviaron invitaciones)",
        }
        self.eventos_calendario.append(evento)
        print(f"    [CALENDAR] Evento tentativo: {titulo} el {fecha.isoformat()}", flush=True)
        return {"ok": True, **evento}
