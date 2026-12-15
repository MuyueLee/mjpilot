FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MJPILOT_DB=/data/mjpilot.db

WORKDIR /app
COPY mjpilot ./mjpilot
COPY mjpilot/rules.yaml ./mjpilot/rules.yaml

RUN mkdir -p /data && useradd -r -u 10001 mjpilot && chown -R mjpilot /data /app
USER mjpilot

EXPOSE 9700
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import socket,sys;s=socket.create_connection(('127.0.0.1',9700),3);s.close()" || exit 1

ENTRYPOINT ["python", "-m", "mjpilot"]
CMD ["serve", "--host", "0.0.0.0", "--port", "9700"]
