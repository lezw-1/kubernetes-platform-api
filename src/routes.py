"""API route definitions."""

import os
import httpx
from pymongo.database import Database
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File

from auth import verify_token, require_client_role

router = APIRouter()

MULTIAGENT_TIMEOUT = int(os.environ.get("MULTIAGENT_TIMEOUT", "1200"))  # Timeout in seconds for multiagent requests


def get_routes(agent_db: Database) -> APIRouter:
    """Build and return the router with injected dependencies."""

    @router.get("/health")
    def health():
        """Liveness check."""
        return {"status": "ok"}

    @router.get("/promises", dependencies=[Depends(verify_token)])
    def get_promises():
        """Return all promises from the agent database."""
        promises = list(agent_db["promises"].find({}, {"_id": 0}))
        return promises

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
        multiagent_url = os.environ["MULTIAGENT_URL"]
        content = await file.read()
        # Forward file to multiagent service and return its response
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{multiagent_url}/chronsorting",
                files={"file": (file.filename, content, file.content_type)},
                timeout=MULTIAGENT_TIMEOUT,
            )
            response.raise_for_status()
            return response.json()

    return router
