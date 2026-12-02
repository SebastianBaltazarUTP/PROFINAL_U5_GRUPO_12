"""Cliente HTTP mínimo (solo librería estándar) para la API de TermoRack."""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class ErrorAPI(Exception):
    pass


class ClienteTermoRack:
    def __init__(self, base_url: str, timeout: float = 5.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _solicitar(self, metodo: str, ruta: str, cuerpo: dict | None = None) -> dict:
        datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
        req = urllib.request.Request(self.base_url + ruta, data=datos, method=metodo,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            try:
                detalle = json.loads(error.read().decode("utf-8")).get("error", "")
            except Exception:
                detalle = ""
            raise ErrorAPI(f"La API respondió {error.code}: {detalle or error.reason}") from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise ErrorAPI(f"No se pudo conectar con la API de TermoRack ({self.base_url}): {error}") from error

    def get(self, ruta: str) -> dict:
        return self._solicitar("GET", ruta)

    def post(self, ruta: str, cuerpo: dict) -> dict:
        return self._solicitar("POST", ruta, cuerpo)
