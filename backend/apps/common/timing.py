"""Temporary diagnostics: prints one line per /api request with its total time,
how many SQL queries it ran and how long the SQL took. Remove once the slow spot is found."""

import time

from django.db import connection
from django.test.utils import CaptureQueriesContext


class RequestTimingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith("/api/"):
            return self.get_response(request)
        start = time.perf_counter()
        with CaptureQueriesContext(connection) as ctx:
            response = self.get_response(request)
        total = time.perf_counter() - start
        sql = sum(float(q["time"]) for q in ctx.captured_queries)
        print(
            f"[timing] {request.method} {request.get_full_path()[:90]} total={total:.2f}s "
            f"queries={len(ctx.captured_queries)} sql={sql:.2f}s",
            flush=True,
        )
        return response
