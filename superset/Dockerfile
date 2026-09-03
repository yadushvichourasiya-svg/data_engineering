FROM apache/superset:4.1.1

USER root
RUN pip install --no-cache-dir mysql-connector-python==9.0.0

COPY --chmod=755 superset/init.sh /app/superset/init.sh
USER superset
