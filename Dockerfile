# Imagen única para los tres microservicios de ActaFácil.
# El servicio que arranca se elige con la variable SERVICE:
#   docker build -t actafacil .
#   docker run -p 8001:8000 -e SERVICE=auth_service actafacil
# Lo normal es levantarlos todos juntos con: docker compose up --build
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Europe/Madrid     DATA_DIR=/data \
    SERVICE=auth_service \
    PORT=8000

WORKDIR /app

# Primero las dependencias, así Docker reutiliza esta capa si solo cambia el código.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY models/ models/
COPY common/ common/
COPY auth_service/ auth_service/
COPY comunidades_service/ comunidades_service/
COPY juntas_service/ juntas_service/
COPY web_service/ web_service/

# Usuario sin privilegios: el contenedor no corre como root.
# /data es donde cada servicio guarda sus datos (se monta como volumen en docker-compose).
RUN useradd --create-home --uid 1000 appuser     && mkdir /data && chown appuser:appuser /data
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health')"

CMD ["sh", "-c", "uvicorn ${SERVICE}.main:app --host 0.0.0.0 --port ${PORT}"]
