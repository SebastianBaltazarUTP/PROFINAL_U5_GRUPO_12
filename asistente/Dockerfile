# Panel web + asistente de IA de TermoRack (evolución de la TA1-TA2, ahora con OpenAI)
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PORT=5000
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY asistente.py app.py cliente_api.py system_prompt.py ./
COPY backends ./backends
COPY herramientas ./herramientas
COPY templates ./templates
COPY static ./static

RUN useradd --create-home web
USER web

EXPOSE 5000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=6 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/health', timeout=2)"

CMD ["python", "app.py"]
