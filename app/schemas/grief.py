"""
Grief Score API schemas.
Grief Score = severity × days_open × affected_population_estimate
"""
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Literal


class GriefScoreResponse(BaseModel):
    """Grief score for a single complaint."""
    complaint_id: str
    grief_score: float = Field(..., description="Current grief score")
    severity: int
    days_open: int
    affected_population: int = Field(default=100, description="Estimated affected people")
    threshold_crossed: bool = Field(default=False, description="True if moral alert triggered")
    computed_at: datetime


class WardGriefSummary(BaseModel):
    """Aggregated grief metrics for a ward."""
    ward_id: str
    total_grief: float = Field(..., description="Sum of all active complaint grief scores")
    avg_grief: float
    max_grief: float
    complaint_count: int
    critical_count: int = Field(..., description="Complaints with grief > threshold")
    computed_at: datetime


class LeaderboardEntry(BaseModel):
    """Single entry in grief leaderboard."""
    rank: int
    ward_id: str
    ward_name: str | None = None
    total_grief: float
    complaint_count: int
    critical_count: int
    trend: Literal["improving", "stable", "worsening"] = "stable"


class LeaderboardResponse(BaseModel):
    """Ward leaderboard ranked by grief scores."""
    entries: list[LeaderboardEntry]
    computed_at: datetime
    total_wards: int


class MoralAlert(BaseModel):
    """A moral alert triggered when grief crosses threshold."""
    alert_id: str
    complaint_id: str
    ward_id: str
    grief_score: float
    threshold: float
    complaint_type: str
    description: str
    days_open: int
    affected_population: int
    ai_narrative: str | None = Field(default=None, description="Gemini-generated moral message")
    triggered_at: datetime
    acknowledged: bool = False
    acknowledged_by: str | None = None
    acknowledged_at: datetime | None = None


class AlertsResponse(BaseModel):
    """List of active moral alerts."""
    alerts: list[MoralAlert]
    total: int
    unacknowledged: int


class AlertRespondRequest(BaseModel):
    """Request to acknowledge/respond to a moral alert."""
    alert_id: str
    response_note: str = Field(..., min_length=10, max_length=500)
    action_taken: Literal["acknowledged", "dispatched", "escalated", "deferred"]


class AlertRespondResponse(BaseModel):
    """Response after acknowledging an alert."""
    alert_id: str
    status: str
    responded_at: datetime
    message: str
