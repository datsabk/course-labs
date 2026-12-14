FROM python:3.13.3-alpine3.21

WORKDIR /app
COPY app.py /app/app.py

ENV HOST=0.0.0.0
ENV PORT=8080

EXPOSE 8080
USER 1000:1000

CMD ["python", "/app/app.py"]
