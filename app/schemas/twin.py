from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


# ------------------------------------------------------------------
# NODE SCHEMAS
# ------------------------------------------------------------------

class CascadeRisk(BaseModel):
    """A downstream node at risk if parent fails"""
    node_id: str
    node_type: str
    node_name: str
    failure_probability: float = Field(..., ge=0, le=1)
    timeline_days: int


class NodeSummary(BaseModel):
    """Lightweight node for map rendering"""
    node_id: str
    node_type: str  # drain, road, transformer, water_main, etc.
    name: str
    lat: float
    lng: float
    health_score: float = Field(..., ge=0, le=100)
    complaint_count: int = 0
    zone_type: Optional[str] = None  # residential, commercial, school, hospital


class NodeDetail(BaseModel):
    """Full node detail with cascade chain"""
    node_id: str
    node_type: str
    name: str
    lat: float
    lng: float
    health_score: float
    risk_trajectory: str = "stable"  # stable | worsening | recovering
    confidence: str = "medium"  # low | medium | high
    complaint_count: int = 0
    last_complaint_date: Optional[datetime] = None
    last_maintenance_date: Optional[datetime] = None
    age_years: Optional[int] = None
    zone_type: Optional[str] = None
    cascade_chain: list[CascadeRisk] = []
    shap_explanation: Optional[dict] = None  # from Model 2


# ------------------------------------------------------------------
# RESPONSE SCHEMAS
# ------------------------------------------------------------------

class NodesResponse(BaseModel):
    """GET /api/twin/nodes"""
    nodes: list[NodeSummary]
    ward_id: str
    total: int


# ------------------------------------------------------------------
# MORNING BRIEF SCHEMAS
# ------------------------------------------------------------------

class BriefItem(BaseModel):
    """Single item in the morning brief"""
    node_id: str
    node_name: str
    node_type: str
    health_score: float
    issue_summary: str
    recommended_action: str
    lat: float
    lng: float


class MorningBrief(BaseModel):
    """GET /api/twin/brief"""
    brief_id: str
    generated_at: datetime
    ward_id: str
    immediate_attention: list[BriefItem]  # Act in 24-48 hours
    monitoring: list[BriefItem]  # Watch closely
    resolved_since_yesterday: list[BriefItem]
    ai_narrative: Optional[str] = None  # LLM-generated summary


class BriefAcknowledgeRequest(BaseModel):
    """POST /api/twin/brief/acknowledge"""
    brief_id: str


class BriefAcknowledgeResponse(BaseModel):
    message: str
    acknowledged_at: datetime
