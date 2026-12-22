# The ready-made image. app/static is already built, so there is nothing to compile.
FROM python:3.13-alpine
COPY app /app
COPY skills/jobrat/SKILL.md LICENSE /app/
ENV DATA_DIR=/data RUN_AS=1000:1000 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 TZ=UTC
VOLUME /data
EXPOSE 2412
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s --start-interval=2s CMD ["python", "/app/health.py"]
CMD ["python", "/app/server.py"]
