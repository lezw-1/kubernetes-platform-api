import redis


class RedisConnection:
    """Owns the shared Redis client used for search_job bookkeeping."""

    def __init__(self, redis_url: str) -> None:
        """Initialize the client.

        Args:
            redis_url: Redis connection string.
        """
        self.client = redis.Redis.from_url(redis_url, decode_responses=True)

    def ping(self) -> None:
        """Ping Redis to verify connectivity."""
        self.client.ping()
