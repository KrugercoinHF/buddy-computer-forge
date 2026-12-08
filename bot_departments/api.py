"""Owner-authenticated advisory routing API for bot departments."""
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel, Field
from typing import Optional
import os, hmac
from buddy.config import DEFAULT_OWNER_TOKEN
from .router import route_task, load_registry, RoutingError
from outsourcing_agency.api import router as outsourcing_router

router = APIRouter(prefix="/api/bot-departments", tags=["bot-departments"])

def require_owner_token(authorization: str | None = Header(default=None)):
    token = os.getenv("BUDDY_OWNER_TOKEN", DEFAULT_OWNER_TOKEN)
    if not token or not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="owner authorization required")
    if not hmac.compare_digest(authorization[7:], token):
        raise HTTPException(status_code=401, detail="invalid owner token")

# Protect every agency intake and provider-status endpoint by default.
router.include_router(outsourcing_router, prefix="/agency", dependencies=[Depends(require_owner_token)])

class RouteRequest(BaseModel):
    task: str = Field(min_length=1, max_length=4000)
    department: Optional[str] = None

@router.get("")
def departments(_: None = Depends(require_owner_token)):
    registry = load_registry()
    return {"version": registry.get("version"), "coordinator": registry.get("coordinator"), "departments": registry["departments"], "menu": registry.get("menu", [])}

@router.post("/route")
def route(request: RouteRequest, _: None = Depends(require_owner_token)):
    try:
        return route_task(request.task, request.department)
    except RoutingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
