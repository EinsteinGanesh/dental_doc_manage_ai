from typing import Optional
from fastapi import Header, HTTPException
from app.config import settings
from app.services.supabase_repo import get_supabase_client


def verify_staff_token(authorization: Optional[str] = Header(None)) -> Optional[str]:
    """
    Validate Supabase JWT Bearer tokens when REQUIRE_AUTH=true (DPDP production mode).
    In local dev (REQUIRE_AUTH=false), allows unauthenticated testing.
    """
    if not settings.require_auth:
        return None

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token.")

    token = authorization.removeprefix("Bearer ").strip()
    client = get_supabase_client()
    if client is None:
        raise HTTPException(status_code=503, detail="Supabase Auth is not configured.")

    user_resp = client.auth.get_user(token)
    if not user_resp or not user_resp.user:
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")
    return user_resp.user.id
