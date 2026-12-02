# Nodo IoT simulado de la sala de servidores (evolución de la TA3)
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY simulacion.py nodo_sala.py ./

# Ejecutar sin privilegios de root
RUN useradd --create-home nodo
USER nodo

CMD ["python", "nodo_sala.py"]
