# The image of shop-demo-otel in the 06-correlate-signals lab: the same Python image as the other labs, plus the
# packages in requirements.txt. It holds no app code: docker-compose.yml mounts lesson 14's app.py and telemetry.py
# at /shop and this folder (shop_metrics.py) at /signals, both read-only, so a code change needs only
#   docker compose restart shop-demo-otel
# Rebuild (docker compose up -d --build shop-demo-otel) only after a change to requirements.txt.
FROM python:3.12.8-slim

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /signals
CMD ["python", "/signals/shop_metrics.py"]
