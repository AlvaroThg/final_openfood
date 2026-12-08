# retrain_service: UNA imagen, dos procesos. Contexto de build: la raíz del repositorio.
#   API:         uvicorn retrain_service.app.main:crear_aplicacion --factory --host 0.0.0.0 --port 8000
#   trabajador:  python -m retrain_service.trabajador.bucle
FROM python:3.12.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

COPY services/constraints.txt /tmp/constraints.txt
COPY services/retrain_service/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt -c /tmp/constraints.txt

COPY ml/pyproject.toml ml/entrenamiento_nutriscore.py /tmp/ml/
RUN pip install /tmp/ml && rm -rf /tmp/ml

COPY services/comun ./comun
COPY services/retrain_service/__init__.py ./retrain_service/__init__.py
COPY services/retrain_service/app ./retrain_service/app
COPY services/retrain_service/trabajador ./retrain_service/trabajador

RUN useradd --system --uid 10001 --no-create-home appuser
USER appuser

EXPOSE 8000
CMD ["uvicorn", "retrain_service.app.main:crear_aplicacion", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
