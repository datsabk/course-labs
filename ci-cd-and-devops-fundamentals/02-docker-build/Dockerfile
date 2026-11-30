# Lab 02-docker-build: the sample app's image.
# Python 3.12 on slim Debian: the same Python version as the workflow's test job.
FROM python:3.12-slim

# Don't write .pyc files, and print output at once instead of buffering it.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /opt/sample-app

# The tests ship in the image (a few kilobytes), so you can run them with Docker alone.
COPY tests/ tests/

# The app goes last: it changes most often, and a change rebuilds only this step.
COPY app/ app/

# Run as the unprivileged user "nobody" from the Debian base image, not as root.
USER nobody

# Default command: print the greeting and exit.
CMD ["python", "-m", "app.greeting"]
