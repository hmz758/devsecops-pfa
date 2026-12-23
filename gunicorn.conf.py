import os

from app.db import init_schema

bind = "0.0.0.0:8000"
workers = 2
# Seul emplacement inscriptible : le conteneur est en lecture seule.
worker_tmp_dir = "/dev/shm"  # nosec B108
accesslog = "-"
control_socket_disable = True


def on_starting(_server):
    init_schema(os.environ["DATABASE_URL"])
