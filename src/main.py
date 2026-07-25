from pymongo import MongoClient
from fastapi import FastAPI, Request
import uvicorn
import logging
import os
import sys
import time

from dotenv import load_dotenv
import prometheus_client

load_dotenv()

from routes import get_routes

logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI()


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

mongo_client = MongoClient(os.environ["MONGO_URL"])
agent_db = mongo_client["agent"]

app.include_router(get_routes(agent_db))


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
