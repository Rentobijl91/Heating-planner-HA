FROM python:3.13-alpine
RUN apk add --no-cache tzdata
WORKDIR /app
COPY planner.py .
COPY web ./web
ENV PYTHONUNBUFFERED=1
CMD ["python", "planner.py"]
