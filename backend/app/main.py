import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.routes import router

app = FastAPI(title="Financial Metrics API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

timing_logger = logging.getLogger("api.timing")
if not timing_logger.handlers:
    timing_logger.addHandler(logging.StreamHandler())
    timing_logger.setLevel(logging.INFO)


@app.middleware("http")
async def timing_middleware(request: Request, call_next):
    """One log line per request with how long it took. Used to decide what to cache."""
    start = time.perf_counter()
    response = await call_next(request)
    duration = (time.perf_counter() - start) * 1000  # ms
    timing_logger.info(
        "%s %s -> %s | %.1fms | cache=%s",
        request.method,
        request.url.path,
        response.status_code,
        duration,
        response.headers.get("X-Cache", "-"),
    )
    return response


app.include_router(router)
