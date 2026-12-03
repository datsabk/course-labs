# Lab 16: the image of the handbook assistant, built by `docker compose up --build -d`.
# Layers, bottom to top: the Python base image, a user and the /data folder, the packages, then your code.
# The packages come before the code, so editing a .py file rebuilds only the last layer, in seconds.
FROM python:3.13.18-slim

# Python writes its output at once instead of in blocks, so `docker compose logs app` shows each line as it happens.
ENV PYTHONUNBUFFERED=1
WORKDIR /app

# An ordinary user to run the app, and /data, where docker-compose.yml mounts the named volume index-data.
# When Docker creates that volume it is empty, so Docker copies this folder's owner into it: appuser may write there.
RUN useradd --create-home appuser && mkdir /data && chown appuser /data

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

USER appuser
EXPOSE 8000
# --host 0.0.0.0: listen on every address of the container. Docker forwards the published port to the container's
# network address, so an app on 127.0.0.1 inside the container would never see a request.
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
