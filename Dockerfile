FROM python:3.12-slim

# Update operating system packages
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/data/flaskr.sqlite

WORKDIR /app

COPY requirements.txt .

# Install Python packages and create non-root user
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid 10001 --no-create-home appuser \
    && mkdir -p /data /app/instance \
    && chown -R 10001:10001 /data /app

COPY --chown=10001:10001 flaskr/ ./flaskr/

COPY --chown=10001:10001 wsgi.py .

USER 10001:10001

EXPOSE 8080

CMD ["waitress-serve", "--listen=0.0.0.0:8080", "wsgi:application"]
