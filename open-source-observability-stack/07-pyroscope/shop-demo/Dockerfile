# The image of shop-demo in the 07-pyroscope lab: the same Python image as the other labs, plus the Pyroscope SDK
# from requirements.txt. It holds no app code: docker-compose.yml mounts ../01-lab-setup/shop-demo at /shop and this
# folder (profiled.py) at /profiling, both read-only, so a code change needs only
#   docker compose restart shop-demo
# Rebuild (docker compose up -d --build shop-demo) only after a change to requirements.txt.
FROM python:3.12.8-slim

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

WORKDIR /profiling
CMD ["python", "/profiling/profiled.py"]
