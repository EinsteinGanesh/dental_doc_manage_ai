from typing import Optional
from fastapi import Depends, Header, HTTPException
from pydantic import BaseModel
from app.config import settings
from app.services.supabase_repo import get_supabase_client


class CurrentStaff(BaseModel):
    id: str
    full_name: str = "Staff"
    role: str = "doctor"


def verify_staff_token(authorization: Optional[str] = Header(None)) -> CurrentStaff:
    """
    Validate Supabase JWT Bearer tokens when REQUIRE_AUTH=true (DPDP production mode)
    and return the authenticated staff member's profile (id, full_name, role).
    In local dev (REQUIRE_AUTH=false), returns a default dev doctor profile.
    """
    if not settings.require_auth:
        return CurrentStaff(id="dev-doctor", full_name="Doctor (Dev)", role="doctor")

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token.")

    token = authorization.removeprefix("Bearer ").strip()
    client = get_supabase_client()
    if client is None:
        raise HTTPException(status_code=503, detail="Supabase Auth is not configured.")

    user_resp = client.auth.get_user(token)
    if not user_resp or not user_resp.user:
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")

    user_id = user_resp.user.id
    prof = (
        client.table("staff_profiles")
        .select("id, full_name, role")
        .eq("id", user_id)
        .limit(1)
        .execute()
    )
    if prof.data:
        row = prof.data[0]
        return CurrentStaff(
            id=row["id"],
            full_name=row.get("full_name") or "Staff",
            role=row.get("role") or "nurse",
        )
    return CurrentStaff(id=user_id, full_name="Staff", role="nurse")


def require_doctor_role(staff: CurrentStaff = Depends(verify_staff_token)) -> CurrentStaff:
    """Allow only doctor or admin roles to access financial/revenue endpoints."""
    if staff.role not in ("doctor", "admin"):
        raise HTTPException(status_code=403, detail="Doctor access required")
    return staff
