# The image of shop-demo 1.1.0 in the 08-capstone-broken-app lab: the same Python image as the other labs, plus the
# packages in requirements.txt. It holds no app code: docker-compose.yml mounts this folder (app.py, telemetry.py)
# read-only at /app, so a code change needs only
#   docker compose restart shop-demo
# Rebuild (docker compose up -d --build shop-demo) only after a change to requirements.txt.
FROM python:3.12.8-slim

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /app
CMD ["python", "/app/app.py"]
