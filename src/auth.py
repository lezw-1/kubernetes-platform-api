"""JWT authentication via IAM JWKS."""

import os
import httpx
from jose import JWTError, jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_jwks_cache: dict | None = None  # In-memory cache for JWKS response

security = HTTPBearer()


def get_jwks() -> dict:
    """Fetch JWKS from IAM, caching the result in memory."""
    global _jwks_cache
    if _jwks_cache is None:
        iam_api_host = os.environ.get("IAM_API_HOST", "http://iam")
        iam_subpath = os.environ.get("IAM_SUBPATH", "/iam")
        jwks_url = f"{iam_api_host}{iam_subpath}/realms/ai-system/protocol/openid-connect/certs"
        _jwks_cache = httpx.get(jwks_url, timeout=5).json()
    return _jwks_cache  # type: ignore[return-value]


def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)) -> dict:
    """Validate a Bearer JWT against the IAM JWKS."""
    try:
        jwks = get_jwks()
        return jwt.decode(credentials.credentials, jwks,
                          options={"verify_aud": False})
    except (JWTError, Exception):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")


def require_client_role(client_id: str, role: str):
    """Return a dependency that enforces a Keycloak client role from resource_access."""
    def dependency(payload: dict = Depends(verify_token)):
        roles = payload.get("resource_access", {}).get(
            client_id, {}).get("roles", [])
        if role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing role '{role}' for client '{client_id}'")
    return dependency
