from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


# ------------------------------------------------------------------
# NESTED OBJECTS
# ------------------------------------------------------------------

class AIClassification(BaseModel):
    complaint_type: str
    severity: int
    department: str
    entities: list[str]
    confidence: float


class CascadeNode(BaseModel):
    node_id: str
    node_type: str
    node_name: str
    failure_probability: float
    timeline_days: int


class HistoricalMatch(BaseModel):
    case_id: str
    similarity: float
    summary: str
    resolved_in_days: Optional[int] = None
    root_cause: Optional[str] = None


# ------------------------------------------------------------------
# REQUEST SCHEMAS (what comes IN)
# ------------------------------------------------------------------

class ComplaintCreate(BaseModel):
    """
    POST /api/complaints
    Sent by Citizen PWA after voice extraction pre-fills the form.
    """
    description: str = Field(..., min_length=10, max_length=2000)
    complaint_type: str = Field(..., min_length=2, max_length=100)
    severity: int = Field(..., ge=1, le=5)
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    ward_id: str = Field(..., min_length=1, max_length=15)
    voice_recording_url: Optional[str] = None
    photo_url: Optional[str] = None


class ComplaintResolve(BaseModel):
    """PATCH /api/complaints/{id}/resolve"""
    resolution_notes: str = Field(..., min_length=5, max_length=1000)


class ComplaintDispute(BaseModel):
    """POST /api/complaints/{id}/dispute"""
    dispute_reason: str = Field(..., min_length=5, max_length=500)


# ------------------------------------------------------------------
# RESPONSE SCHEMAS (what goes OUT)
# ------------------------------------------------------------------

class ComplaintCreateResponse(BaseModel):
    """Response to POST /api/complaints"""
    complaint_id: str
    status: str
    message: str
    tracking_url: str


class ComplaintSummary(BaseModel):
    """
    Lightweight complaint object for the officer queue list.
    GET /api/complaints?ward_id=...
    """
    complaint_id: str
    complaint_type: str
    description_short: str          # first 100 chars of description
    status: str
    severity: int
    grief_score: float
    days_open: int
    lat: float
    lng: float
    assigned_officer_name: Optional[str] = None
    filed_at: datetime
    dna_cluster_id: Optional[str] = None

    class Config:
        from_attributes = True       # allows building from SQLAlchemy model instances


class ComplaintDetail(BaseModel):
    """
    Full complaint object with all AI outputs.
    GET /api/complaints/{complaint_id}
    """
    complaint_id: str
    description: str
    complaint_type: str
    severity: int
    status: str
    lat: float
    lng: float
    ward_id: str
    photo_url: Optional[str] = None
    voice_recording_url: Optional[str] = None
    filed_at: datetime
    assigned_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    citizen_id: str
    assigned_officer_id: Optional[str] = None
    assigned_officer_name: Optional[str] = None
    grief_score: float
    ai_classification: Optional[AIClassification] = None
    dna_cluster_id: Optional[str] = None
    historical_match: Optional[HistoricalMatch] = None
    cascade_chain: Optional[list[CascadeNode]] = None

    class Config:
        from_attributes = True


class ComplaintListResponse(BaseModel):
    """Response to GET /api/complaints"""
    complaints: list[ComplaintSummary]
    total: int
    page: int
    page_size: int


class ResolveResponse(BaseModel):
    complaint_id: str
    status: str
    resolved_at: datetime
    message: str


class ConfirmResponse(BaseModel):
    complaint_id: str
    status: str
    message: str


class DisputeResponse(BaseModel):
    complaint_id: str
    status: str
    message: str