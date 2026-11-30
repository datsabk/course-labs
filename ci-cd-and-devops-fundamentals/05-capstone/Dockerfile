# Lab 05-capstone: the sample app's image, the same as in 04-deploy: a small web server on port 8080.
# Python 3.12 on slim Debian: the same Python version as the workflow's test job.
FROM python:3.12-slim

# Don't write .pyc files, and print output at once instead of buffering it.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /opt/sample-app

# The tests ship in the image (a few kilobytes), so you can run them with Docker alone.
COPY tests/ tests/

# The app goes after the tests: it changes most often, and a change rebuilds only the steps from here on.
COPY app/ app/

# The commit SHA this image is built from. The workflow passes it with build-args: APP_VERSION=<sha>,
# and the app prints it as "version: <sha>". A build on your laptop without it says "version: dev".
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION}

# Run as the unprivileged user "nobody" from the Debian base image, not as root.
USER nobody

# Documentation only: the app listens on port 8080 inside the container. compose.yaml publishes it.
EXPOSE 8080

# Default command: start the web server.
CMD ["python", "-m", "app.server"]
