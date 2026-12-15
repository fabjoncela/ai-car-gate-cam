FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml ./
COPY gate ./gate
RUN pip install --no-cache-dir . \
    && useradd --create-home gate \
    && install -d -o gate -g gate /data /home/gate/.cache
USER gate
ENTRYPOINT ["ai-car-gate", "--db", "/data/allowlist.sqlite3"]
