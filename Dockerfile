FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y git \
 && pip install --no-cache-dir \
    git+https://github.com/truenas/api_client.git@TS-25.10.2.1 \
 && apt-get remove -y git \
 && apt-get autoremove -y \
 && rm -rf /var/lib/apt/lists/*

COPY unlocker.py /app/unlocker.py

ENTRYPOINT ["python", "/app/unlocker.py"]