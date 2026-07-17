FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1

LABEL org.opencontainers.image.title="TrueNAS Dataset Unlocker"
LABEL org.opencontainers.image.description="Ephemeral encrypted dataset unlock utility"

WORKDIR /app

RUN pip install --no-cache-dir websocket-client \
 && useradd -r -u 10001 unlocker

COPY --chown=unlocker:unlocker unlocker.py /app/unlocker.py

RUN chmod 755 /app/unlocker.py

USER unlocker

ENTRYPOINT ["python", "/app/unlocker.py"]