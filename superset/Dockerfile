FROM apache/superset:4.1.1

USER root
# Superset's MySQL engine spec imports ``MySQLdb`` when it maps chart result
# types. PyMySQL registers a compatible pure-Python MySQLdb module at startup.
RUN pip install --no-cache-dir mysql-connector-python==9.0.0 PyMySQL==1.1.1

COPY --chmod=755 superset/init.sh /app/superset/init.sh
COPY superset/superset_config.py /app/pythonpath/superset_config.py
USER superset
