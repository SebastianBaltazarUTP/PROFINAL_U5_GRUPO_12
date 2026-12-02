# -*- coding: utf-8 -*-
"""Persistencia en SQLite: lecturas, racks e incidentes."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS racks (
    rack_id     TEXT PRIMARY KEY,
    nombre      TEXT NOT NULL,
    ultima_ts   REAL
);
CREATE TABLE IF NOT EXISTS lecturas (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    rack_id      TEXT NOT NULL,
    ts           REAL NOT NULL,
    temperatura  REAL NOT NULL,
    humedad      REAL,
    modo         TEXT
);
CREATE INDEX IF NOT EXISTS idx_lecturas_rack_ts ON lecturas (rack_id, ts);
CREATE TABLE IF NOT EXISTS incidentes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    rack_id       TEXT NOT NULL,
    nivel         TEXT NOT NULL,
    estado        TEXT NOT NULL DEFAULT 'abierto',
    inicio_ts     REAL NOT NULL,
    fin_ts        REAL,
    temp_inicio   REAL NOT NULL,
    temp_max      REAL NOT NULL,
    ticket_id     TEXT
);
"""


class Almacen:
    def __init__(self, ruta: str = ":memory:"):
        if ruta != ":memory:":
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(ruta, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(ESQUEMA)
            self._conn.commit()

    def _ejecutar(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _consultar(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            return [dict(fila) for fila in self._conn.execute(sql, params).fetchall()]

    # ------------------------------------------------------------------ lecturas
    def guardar_lectura(self, rack_id: str, nombre: str, ts: float, temperatura: float,
                        humedad: float | None, modo: str | None) -> None:
        self._ejecutar(
            "INSERT INTO lecturas (rack_id, ts, temperatura, humedad, modo) VALUES (?, ?, ?, ?, ?)",
            (rack_id, ts, temperatura, humedad, modo),
        )
        self._ejecutar(
            "INSERT INTO racks (rack_id, nombre, ultima_ts) VALUES (?, ?, ?) "
            "ON CONFLICT(rack_id) DO UPDATE SET nombre = excluded.nombre, ultima_ts = excluded.ultima_ts",
            (rack_id, nombre, ts),
        )

    def racks(self) -> list[dict]:
        return self._consultar("SELECT rack_id, nombre, ultima_ts FROM racks ORDER BY rack_id")

    def ultimas_lecturas(self, rack_id: str, cantidad: int) -> list[dict]:
        filas = self._consultar(
            "SELECT ts, temperatura, humedad, modo FROM lecturas WHERE rack_id = ? ORDER BY ts DESC LIMIT ?",
            (rack_id, cantidad),
        )
        return list(reversed(filas))

    def lecturas_desde(self, rack_id: str, desde_ts: float) -> list[dict]:
        return self._consultar(
            "SELECT ts, temperatura, humedad, modo FROM lecturas WHERE rack_id = ? AND ts >= ? ORDER BY ts",
            (rack_id, desde_ts),
        )

    def contar_lecturas(self) -> int:
        return self._consultar("SELECT COUNT(*) AS n FROM lecturas")[0]["n"]

    def ultimo_modo(self) -> str | None:
        filas = self._consultar("SELECT modo FROM lecturas ORDER BY ts DESC LIMIT 1")
        return filas[0]["modo"] if filas else None

    def purgar_lecturas(self, antes_ts: float) -> None:
        self._ejecutar("DELETE FROM lecturas WHERE ts < ?", (antes_ts,))

    # ---------------------------------------------------------------- incidentes
    def incidente_abierto(self, rack_id: str) -> dict | None:
        filas = self._consultar(
            "SELECT * FROM incidentes WHERE rack_id = ? AND estado = 'abierto' ORDER BY id DESC LIMIT 1",
            (rack_id,),
        )
        return filas[0] if filas else None

    def abrir_incidente(self, rack_id: str, nivel: str, ts: float, temperatura: float) -> int:
        cur = self._ejecutar(
            "INSERT INTO incidentes (rack_id, nivel, inicio_ts, temp_inicio, temp_max) VALUES (?, ?, ?, ?, ?)",
            (rack_id, nivel, ts, temperatura, temperatura),
        )
        return int(cur.lastrowid)

    def actualizar_incidente(self, incidente_id: int, nivel: str, temp_max: float) -> None:
        self._ejecutar("UPDATE incidentes SET nivel = ?, temp_max = ? WHERE id = ?",
                       (nivel, temp_max, incidente_id))

    def cerrar_incidente(self, incidente_id: int, ts: float) -> None:
        self._ejecutar("UPDATE incidentes SET estado = 'cerrado', fin_ts = ? WHERE id = ?", (ts, incidente_id))

    def vincular_ticket(self, incidente_id: int, ticket_id: str) -> bool:
        cur = self._ejecutar("UPDATE incidentes SET ticket_id = ? WHERE id = ?", (ticket_id, incidente_id))
        return cur.rowcount > 0

    def obtener_incidente(self, incidente_id: int) -> dict | None:
        filas = self._consultar("SELECT * FROM incidentes WHERE id = ?", (incidente_id,))
        return filas[0] if filas else None

    def listar_incidentes(self, estado: str = "todos", limite: int = 20) -> list[dict]:
        if estado in ("abierto", "cerrado"):
            return self._consultar(
                "SELECT * FROM incidentes WHERE estado = ? ORDER BY id DESC LIMIT ?", (estado, limite))
        return self._consultar("SELECT * FROM incidentes ORDER BY id DESC LIMIT ?", (limite,))
