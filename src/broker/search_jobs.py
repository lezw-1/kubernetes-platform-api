from datetime import datetime, timezone
from uuid import uuid4

from celery import Celery
from celery.result import AsyncResult
from redis import Redis

# Redis set holding every search_job id ever created, used to enumerate jobs
_INDEX_KEY = "search_jobs:ids"

# Maps Celery task states to the status vocabulary the frontend expects
_STATUS_BY_STATE = {
    "PENDING": "pending",
    "RECEIVED": "pending",
    "STARTED": "running",
    "RETRY": "running",
    "SUCCESS": "done",
    "FAILURE": "error",
}


class SearchJobsQueue:
    """Dispatches promises search_jobs through Celery and tracks them in Redis."""

    def __init__(self, redis_client: Redis, celery_app: Celery, worker_pool: str = "prefork") -> None:
        """Store the shared Redis client and Celery app used to dispatch tasks.

        Args:
            redis_client: Shared Redis client, used to index and describe jobs.
            celery_app: Celery app used to dispatch the promises.run task and read its status.
            worker_pool: Celery pool the worker runs (e.g. "prefork", "threads"); only
                "prefork" supports terminating an already-running task.
        """
        self._redis = redis_client
        self._celery = celery_app
        self._worker_pool = worker_pool

    def create_job(
        self,
        politician: str | None,
        from_year: int | None = None,
        to_year: int | None = None,
        max_results: int | None = None,
    ) -> str:
        """Dispatch a promises.run task and return its Celery task id as the job id.

        Args:
            politician: Politician name being searched.
            from_year: Lower bound (inclusive) of the year range.
            to_year: Upper bound (inclusive) of the year range.
            max_results: Max search results per query for this job.
        """
        job_id = str(uuid4())
        now = datetime.now(timezone.utc).isoformat()
        self._redis.hset(f"search_job:{job_id}", mapping={
            "politician": politician or "",
            "from_year": from_year if from_year is not None else "",
            "to_year": to_year if to_year is not None else "",
            "max_results": max_results if max_results is not None else "",
            "created_at": now,
        })
        self._redis.sadd(_INDEX_KEY, job_id)
        self._celery.send_task("promises.run", task_id=job_id, kwargs={
            "politician": politician,
            "from_year": from_year,
            "to_year": to_year,
            "max_results": max_results,
        })
        return job_id

    def get_job(self, job_id: str) -> dict | None:
        """Return a search_job by id, or None if it was never created.

        Args:
            job_id: The id of the search_job to fetch.
        """
        fields = self._redis.hgetall(f"search_job:{job_id}")
        if not fields:
            return None
        state = AsyncResult(job_id, app=self._celery).state
        return {
            "id": job_id,
            "politician": fields["politician"] or None,
            "from_year": int(fields["from_year"]) if fields["from_year"] else None,
            "to_year": int(fields["to_year"]) if fields["to_year"] else None,
            "max_results": int(fields["max_results"]) if fields["max_results"] else None,
            "status": _STATUS_BY_STATE.get(state, state.lower()),
            "created_at": fields["created_at"],
        }

    def list_active_jobs(self) -> list[dict]:
        """Return every search_job with status pending or running, oldest first."""
        jobs = (self.get_job(job_id) for job_id in self._redis.smembers(_INDEX_KEY))
        active = [job for job in jobs if job and job["status"] in ("pending", "running")]
        return sorted(active, key=lambda job: job["created_at"])

    def delete_job(self, job_id: str) -> bool:
        """Delete a search_job by id.

        Args:
            job_id: The id of the search_job to delete.

        Returns:
            True if the job existed, False if no matching job existed.
        """
        deleted = self._redis.delete(f"search_job:{job_id}") > 0
        self._redis.srem(_INDEX_KEY, job_id)
        if self._worker_pool == "prefork":
            # prefork can kill the child process running the task outright
            self._celery.control.revoke(job_id, terminate=True)
        else:
            # threads (e.g. local macOS dev) can't terminate a running task,
            # so this only stops it from starting; the search_job existence
            # check the worker task performs before saving covers the rest
            self._celery.control.revoke(job_id)
        AsyncResult(job_id, app=self._celery).forget()
        return deleted

    def delete_active_jobs(self) -> int:
        """Delete every search_job with status pending or running.

        Returns:
            The number of jobs deleted.
        """
        active_ids = [job["id"] for job in self.list_active_jobs()]
        for job_id in active_ids:
            self.delete_job(job_id)
        return len(active_ids)
