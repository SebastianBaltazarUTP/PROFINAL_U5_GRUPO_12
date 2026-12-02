import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "asistente"))
sys.path.insert(0, str(RAIZ / "api"))       # para levantar la API real en memoria
