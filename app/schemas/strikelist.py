"""
Strike List API schemas.
Prioritized action list combining grief scores and cascade predictions.
"""
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Literal


class StrikeItem(BaseModel):
    """Single item in the strike list."""
    rank: int
    complaint_id: str | None = None
    node_id: str | None = None
    item_type: Literal["complaint", "infrastructure"] 
    description: str
    location: str
    ward_id: str
    priority_score: float = Field(..., description="Combined priority score")
    grief_score: float | None = None
    cascade_risk: float | None = None
    days_open: int | None = None
    severity: int | None = None
    recommended_action: str
    dispatch_status: Literal["pending", "dispatched", "completed"] = "pending"


class StrikeListResponse(BaseModel):
    """Prioritized strike list for a ward."""
    items: list[StrikeItem]
    total: int
    ward_id: str
    generated_at: datetime


class DispatchRequest(BaseModel):
    """Request to dispatch team for a strike list item."""
    item_id: str = Field(..., description="complaint_id or node_id")
    team_id: str | None = None
    notes: str | None = None


class DispatchResponse(BaseModel):
    """Response after dispatching."""
    item_id: str
    status: str
    dispatched_at: datetime
    message: str
