# ia_backend. Contexto de build: la raíz del repositorio (necesita ml/ y services/comun).
#   docker build -f services/ia_backend/Dockerfile -t nutriscore/ia_backend .
FROM python:3.12.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# LightGBM necesita la biblioteca de OpenMP.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

COPY services/constraints.txt /tmp/constraints.txt
COPY services/ia_backend/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt -c /tmp/constraints.txt

# El script de entrenamiento con las MISMAS versiones exactas de ML que el trabajador
# (ml/pyproject.toml): si difieren, cargar el modelo falla a propósito.
COPY ml/pyproject.toml ml/entrenamiento_nutriscore.py /tmp/ml/
RUN pip install /tmp/ml && rm -rf /tmp/ml

COPY services/comun ./comun
COPY services/ia_backend/app ./app

RUN useradd --system --uid 10001 --no-create-home appuser
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=40s --retries=5 \
    CMD ["python", "-c", "import urllib.request, sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status != 200)"]

CMD ["uvicorn", "app.main:crear_aplicacion", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
