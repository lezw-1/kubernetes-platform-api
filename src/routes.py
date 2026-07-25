"""API route definitions."""

import logging
import os
import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel

from auth import verify_token, require_client_role
from database import PromisesRepository
from broker import SearchJobsQueue

logger = logging.getLogger(__name__)

router = APIRouter()

# Timeout in seconds for worker requests
WORKER_TIMEOUT = int(os.environ.get("WORKER_TIMEOUT", "1200"))
# Base URL of the worker service, forwarded to by promises and chronsorting routes
WORKER_URL = os.environ["WORKER_URL"]


class PromisesTriggerRequest(BaseModel):
    """Request body for triggering a promises run."""
    politician: str | None = None
    from_year: int | None = None
    to_year: int | None = None
    max_results: int = 20


def get_routes(promises_repo: PromisesRepository, search_jobs_queue: SearchJobsQueue) -> APIRouter:
    """Build and return the router with injected dependencies.

    Args:
        promises_repo: Repository used to read saved promises directly from the database.
        search_jobs_queue: Dispatches and tracks promises-search jobs via Celery/Redis.
    """

    # ============================================================================
    # General
    # ============================================================================
    @router.get("/health")
    def health():
        """Liveness check."""
        return {"status": "ok"}

    # ============================================================================
    # Promises
    # ============================================================================
    @router.post(
        "/v1/promises",
        status_code=202,
        dependencies=[Depends(require_client_role("promises", "viewer"))],
    )
    def promises_trigger(request: PromisesTriggerRequest | None = None):
        """Queue a promises search_job for a worker to pick up, and return its id."""
        politician = request.politician if request else None
        try:
            job_id = search_jobs_queue.create_job(
                politician,
                request.from_year if request else None,
                request.to_year if request else None,
                request.max_results if request else 20,
            )
        except Exception as exc:
            logger.error("search_job creation failed for politician=%s: %s", politician, exc)
            raise HTTPException(status_code=500, detail="Failed to queue search_job") from exc
        logger.info("search_job created: id=%s politician=%s", job_id, politician)
        return {"job_id": job_id}

    @router.get(
        "/v1/promises/jobs",
        dependencies=[Depends(require_client_role("promises", "viewer"))],
    )
    def promises_jobs_list():
        """Return every active (pending or running) search_job, for the Active Jobs panel."""
        return search_jobs_queue.list_active_jobs()

    @router.get(
        "/v1/promises/jobs/{job_id}",
        dependencies=[Depends(require_client_role("promises", "viewer"))],
    )
    def promises_job_status(job_id: str):
        """Return a search_job's current status, for polling by the frontend."""
        job = search_jobs_queue.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"search_job {job_id} not found")
        return job

    @router.delete(
        "/v1/promises/jobs/{job_id}",
        dependencies=[Depends(require_client_role("promises", "admin"))],
    )
    def promises_job_delete(job_id: str):
        """Delete a single search_job."""
        if not search_jobs_queue.delete_job(job_id):
            raise HTTPException(status_code=404, detail=f"search_job {job_id} not found")
        return {"deleted": True}

    @router.delete(
        "/v1/promises/jobs",
        dependencies=[Depends(require_client_role("promises", "admin"))],
    )
    def promises_jobs_delete_all():
        """Delete every active (pending or running) search_job."""
        deleted_count = search_jobs_queue.delete_active_jobs()
        return {"deleted_count": deleted_count}

    @router.get("/promises", dependencies=[Depends(require_client_role("promises", "viewer"))])
    def get_promises(
        politician: str | None = None,
        from_year: int | None = None,
        to_year: int | None = None,
    ):
        """Search saved promises by politician name and/or a range of years."""
        return promises_repo.list_promises(politician, from_year, to_year)

    @router.delete("/promises", dependencies=[Depends(require_client_role("promises", "admin"))])
    def clear_promises():
        """Delete all saved promises from the database."""
        deleted_count = promises_repo.clear_promises()
        return {"deleted_count": deleted_count}

    # ============================================================================
    # Chronsorting
    # ============================================================================

    @router.post("/v1/chronsorting", dependencies=[Depends(require_client_role("chronsorting", "viewer"))])
    async def chronsorting_upload(file: UploadFile = File(...)):
        """Accept a .pdf or .txt file upload and forward it to the ChronSorting service."""
        # Validate file type is PDF, TXT, or DOCX
        allowed = {
            "application/pdf",
            "text/plain",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }
        if file.content_type not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file type: {file.content_type}. Only PDF, TXT, and DOCX are allowed.",
            )
        # Read file bytes into memory
        content = await file.read()
        # Forward file to worker service and return its response
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{WORKER_URL}/chronsorting",
                files={"file": (file.filename, content, file.content_type)},
                timeout=WORKER_TIMEOUT,
            )
            response.raise_for_status()
            return response.json()

    return router
