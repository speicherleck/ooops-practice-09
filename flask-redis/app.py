import os
import socket

import redis
from flask import Flask, Response

app = Flask(__name__)
cache = redis.Redis(
    host=os.getenv("REDIS_HOST", "redis"),
    port=int(os.getenv("REDIS_PORT", "6379")),
    decode_responses=True,
)
app_version = os.getenv("APP_VERSION", "v1")


def get_hit_count() -> int:
    return int(cache.get("hits") or 0)


@app.route("/")
def hello():
    count = cache.incr("hits")
    return (
        f"Hello from Kubernetes {app_version}! Views: {count}. "
        f"Pod: {socket.gethostname()}\n"
    )


@app.route("/metrics")
def metrics():
    body = (
        "# HELP view_count Flask-Redis-App visit counter\n"
        "# TYPE view_count counter\n"
        f'view_count{{service="Flask-Redis-App"}} {get_hit_count()}\n'
    )
    return Response(body, mimetype="text/plain")
