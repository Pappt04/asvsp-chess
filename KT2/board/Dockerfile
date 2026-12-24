FROM python:3.11-slim-bullseye
RUN pip install --no-cache-dir chess==1.11.2 psycopg2-binary==2.9.11
WORKDIR /app
COPY . .
CMD ["python", "-u", "server.py"]
