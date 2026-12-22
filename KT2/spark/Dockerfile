FROM apache/spark:4.2.0-java17

USER root
# Kafka izvor, Delta Lake i PostgreSQL JDBC drajver ulaze u sliku, pa klaster ne zavisi od Maven-a.
RUN /opt/spark/bin/spark-submit \
      --conf spark.jars.ivy=/tmp/ivy \
      --packages org.apache.spark:spark-sql-kafka-0-10_2.13:4.2.0,io.delta:delta-spark_4.2_2.13:4.5.0,org.postgresql:postgresql:42.7.15 \
      --class org.apache.spark.examples.SparkPi \
      /opt/spark/examples/jars/spark-examples_2.13-4.2.0.jar 1 \
    && cd /tmp/ivy/jars \
    # Ivy povlači i starije verzije biblioteka koje Spark već ima (Jackson, Parquet...); dve verzije na classpath-u
    # obaraju Delta ekstenziju, pa se kopiraju samo biblioteke kojih u Spark-u nema.
    && for jar in *.jar; do \
         artifact=$(echo "$jar" | sed -E 's/^[^_]+_//; s/-[0-9][0-9.]*(-[a-z0-9]+)?\.jar$//'); \
         ls /opt/spark/jars | grep -qE "^${artifact}-[0-9]" || cp "$jar" /opt/spark/jars/; \
       done \
    && cd / && rm -rf /tmp/ivy

# chess ponavlja partije na izvršiocima, psycopg2 upisuje rezultate toka (JDBC upis u Spark-u nema upsert).
RUN pip install --no-cache-dir chess==1.11.2 psycopg2-binary==2.9.11

COPY spark-defaults.conf /opt/spark/conf/spark-defaults.conf
ENV PYSPARK_PYTHON=python3 PATH="/opt/spark/bin:${PATH}"
USER spark
