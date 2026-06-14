"""RuntimeOS Pydantic models."""
from pydantic import BaseModel, Field
from typing import Optional
import uuid


class SharedContext(BaseModel):
    product_stage: str = "mvp"
    environment: str = "startup"
    performance_profile: str = "standard"
    infra_constraints: list[str] = []
    compliance_scope: str = "none"
    scaling_assumption: str = "<10k"
    cost_sensitivity: str = "medium"
    observability_req: str = "standard"


class TaskPayload(BaseModel):
    session_id: Optional[uuid.UUID] = None
    project_id: str
    task: str
    tier: str = "T2"
    mode: str = "PRODUCT"
    shared_context: SharedContext = Field(default_factory=SharedContext)


class ValidationResult(BaseModel):
    validation_type: str
    tool_used: Optional[str]
    passed: bool
    output: Optional[str]
    error_details: Optional[str]
    duration_ms: Optional[int]
