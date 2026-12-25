# syntax=docker/dockerfile:1

# 1. The web interface
FROM node:24-alpine AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# 2. Python packages, in their own folder so pip and its cache stay behind
FROM python:3.13-alpine AS packages
COPY server/requirements.txt .
RUN pip install --no-cache-dir --no-compile --prefix=/install -r requirements.txt

# 3. What runs
FROM python:3.13-alpine
RUN apk add --no-cache ffmpeg tzdata \
 && addgroup -g 1000 clips && adduser -D -H -u 1000 -G clips clips \
 && mkdir /data /videos && chown clips:clips /data /videos
COPY --from=packages /install /usr/local
WORKDIR /app
COPY server/app ./app
COPY --from=web /src/server/static ./static
RUN python -m compileall -q /app/app /usr/local/lib/python3.13/site-packages
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATA_DIR=/data VIDEOS_DIR=/videos \
    FORWARDED_ALLOW_IPS=127.0.0.0/8,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7
USER clips
EXPOSE 8080
VOLUME ["/data", "/videos"]
HEALTHCHECK --interval=30s --timeout=6s --start-period=30s --start-interval=2s \
  CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/healthz"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--proxy-headers", "--no-server-header", "--no-access-log"]
