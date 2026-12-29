FROM apache/airflow:3.3.2-python3.10

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*
# Spark from the cluster image: the driver and the executors have the same version and the same JARs (Delta, Kafka, JDBC).
COPY --from=chess-spark /opt/spark /opt/spark
ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 SPARK_HOME=/opt/spark \
    PYSPARK_PYTHON=python3 PATH="/opt/spark/bin:${PATH}"

USER airflow
RUN pip install --no-cache-dir \
      --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.3.2/constraints-3.10.txt \
      requests zstandard
