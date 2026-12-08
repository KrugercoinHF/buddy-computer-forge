"""FastAPI routes for the advisory-only outsourcing intake."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .service import IntakeError, build_service_plan

router = APIRouter(prefix="/api/outsourcing", tags=["outsourcing-agency"])

class IntakeRequest(BaseModel):
    process: str = Field(min_length=1, max_length=2000, description="Describe the business process; do not include personal, payroll, financial-account or credential data.")
    service: str = Field(default="general_operations", max_length=40)
    industry: str = Field(default="unspecified", max_length=100)

@router.post("/intake")
def create_intake_plan(request: IntakeRequest) -> dict:
    try:
        return build_service_plan(request.model_dump())
    except IntakeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@router.get("/providers")
def provider_status() -> dict:
    from .service import PROVIDERS
    return {"providers": PROVIDERS, "live_inference_enabled": False}
