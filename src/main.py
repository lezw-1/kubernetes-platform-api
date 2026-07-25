from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
import uvicorn
import logging
import os
import sys
import time

from dotenv import load_dotenv
import prometheus_client

load_dotenv()

from database import MongoConnection, PromisesRepository
from broker import RedisConnection, celery_app, SearchJobsQueue
from routes import get_routes

logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

# Shared MongoDB connection — connected at module load
_connection = MongoConnection(os.environ["MONGO_URL"])
# Promises repository — reuses the shared connection
_promises_repo = PromisesRepository(_connection.db)
# Shared Redis connection — used for search_job bookkeeping
_redis_connection = RedisConnection(os.environ["REDIS_URL"])
# Search jobs queue — dispatches and tracks promises-search jobs via Celery/Redis
_search_jobs_queue = SearchJobsQueue(
    _redis_connection.client,
    celery_app,
    worker_pool=os.environ.get("CELERY_POOL", "prefork"),
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Verify MongoDB and Redis are reachable before accepting traffic."""
    _connection.ping()
    _redis_connection.ping()
    yield


app = FastAPI(lifespan=lifespan)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log method, path on arrival and status+duration on completion."""
    logger.info("%s %s received", request.method, request.url.path)
    start = time.monotonic()
    response = await call_next(request)
    duration_ms = (time.monotonic() - start) * 1000
    logger.info(
        "%s %s %s %.1fms",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response

# This registers all API routes
app.include_router(get_routes(_promises_repo, _search_jobs_queue))


if __name__ == "__main__":
    # Start metrics HTTP server
    prometheus_client.start_http_server(
        int(os.environ.get("METRICS_PORT", "8001")))

    logger.info("Platform API of AI System started.")
    logger.info(
        "starting with: port=%s metrics_port=%s",
        os.environ.get("PORT", "8000"),
        os.environ.get("METRICS_PORT", "8000"),
    )

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000")),
        log_level="info",
        log_config=None,  # use root logger config set above
    )
