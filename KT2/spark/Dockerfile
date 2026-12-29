FROM apache/spark:4.2.0-java17

USER root
# The Kafka source, Delta Lake and the PostgreSQL JDBC driver go into the image, so the cluster does not depend on Maven.
RUN /opt/spark/bin/spark-submit \
      --conf spark.jars.ivy=/tmp/ivy \
      --packages org.apache.spark:spark-sql-kafka-0-10_2.13:4.2.0,io.delta:delta-spark_4.2_2.13:4.5.0,org.postgresql:postgresql:42.7.15 \
      --class org.apache.spark.examples.SparkPi \
      /opt/spark/examples/jars/spark-examples_2.13-4.2.0.jar 1 \
    && cd /tmp/ivy/jars \
    # Ivy also pulls older versions of libraries Spark already has (Jackson, Parquet...); two versions on the classpath
    # break the Delta extension, so only the libraries missing from Spark are copied.
    && for jar in *.jar; do \
         artifact=$(echo "$jar" | sed -E 's/^[^_]+_//; s/-[0-9][0-9.]*(-[a-z0-9]+)?\.jar$//'); \
         ls /opt/spark/jars | grep -qE "^${artifact}-[0-9]" || cp "$jar" /opt/spark/jars/; \
       done \
    && cd / && rm -rf /tmp/ivy

# chess replays the games on the executors, psycopg2 writes the stream results (the JDBC writer in Spark has no upsert).
RUN pip install --no-cache-dir chess==1.11.2 psycopg2-binary==2.9.11

# Stockfish 14 and Maia-3 rate the moves in time_trouble.py; the same model as in board/Dockerfile.
RUN pip install --no-cache-dir numpy==2.2.6 onnxruntime==1.23.2 && mkdir /model
ADD --checksum=sha256:47172964fecdc8ee8018e15059dc679baef550766bc7adacec227ada1288624b --chmod=644 \
    https://raw.githubusercontent.com/CSSLab/maia-platform-frontend/391ba4f25f25a2bd3f9ba253f24a1a1c33eee96d/public/maia3/maia3_simplified.onnx \
    /model/maia3.onnx
RUN apt-get update && apt-get install -y --no-install-recommends stockfish && rm -rf /var/lib/apt/lists/*

COPY spark-defaults.conf /opt/spark/conf/spark-defaults.conf
ENV PYSPARK_PYTHON=python3 PATH="/opt/spark/bin:${PATH}"
USER spark
