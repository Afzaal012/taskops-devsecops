"""Production entry point wrapping the original Flaskr application."""
import os
from pathlib import Path

from flask import request, g
from prometheus_client import Counter, Histogram, make_wsgi_app
from werkzeug.middleware.dispatcher import DispatcherMiddleware

from flaskr import create_app
from flaskr.db import init_db

requests_total = Counter(
    "flaskr_http_requests_total", "HTTP requests", ["method", "route", "status"]
)
request_duration = Histogram(
    "flaskr_http_request_duration_seconds", "HTTP request duration", ["route"]
)

secret = os.environ.get("SECRET_KEY")
if not secret:
    raise RuntimeError("Set SECRET_KEY in your environment.")
db_path = Path(os.environ.get("DATABASE_PATH", "./data/flaskr.sqlite")).resolve()
db_path.parent.mkdir(parents=True, exist_ok=True)
app = create_app({"SECRET_KEY": secret, "DATABASE": str(db_path)})

# Flaskr's init_db resets tables: run only when the database does not exist.
if not db_path.exists():
    with app.app_context():
        init_db()


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.before_request
def start_timer():
    import time
    g.request_start = time.perf_counter()


@app.after_request
def record_metrics(response):
    import time
    route = request.url_rule.rule if request.url_rule else "unmatched"
    requests_total.labels(request.method, route, str(response.status_code)).inc()
    if hasattr(g, "request_start"):
        request_duration.labels(route).observe(time.perf_counter() - g.request_start)
    return response


application = DispatcherMiddleware(app, {"/metrics": make_wsgi_app()})
