# The image of shop-demo-otel (lesson 14): the same Python image as 01-lab-setup, plus the packages in
# requirements.txt. Build and start it from the lab folder with:
#   docker compose up -d --build shop-demo-otel
# Run that again after every edit to app.py or telemetry.py: the code is copied into the image at build time.
FROM python:3.12.8-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py telemetry.py ./

CMD ["python", "app.py"]
