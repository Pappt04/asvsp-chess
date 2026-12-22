FROM python:3.11-slim-bullseye
RUN pip install --no-cache-dir chess==1.11.2 confluent-kafka==2.12.2
WORKDIR /app
COPY . .
CMD ["python", "-u", "simulate.py"]
