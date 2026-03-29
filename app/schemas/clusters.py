"""
DNA Clusters API schemas.
Clusters group similar complaints using DBSCAN on embeddings.
"""
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class ClusterSummary(BaseModel):
    """Summary of a complaint cluster."""
    cluster_id: str
    complaint_count: int
    dominant_type: str = Field(..., description="Most common complaint type in cluster")
    avg_severity: float
    avg_grief_score: float
    centroid_lat: float
    centroid_lng: float
    ward_id: str
    sample_description: str = Field(..., description="Representative complaint text")
    created_at: datetime


class ClusterListResponse(BaseModel):
    """List of clusters for a ward."""
    clusters: list[ClusterSummary]
    total: int
    ward_id: str


class ClusterDetail(BaseModel):
    """Full cluster detail with member complaints."""
    cluster_id: str
    complaint_count: int
    dominant_type: str
    avg_severity: float
    avg_grief_score: float
    centroid_lat: float
    centroid_lng: float
    ward_id: str
    complaints: list[dict] = Field(..., description="List of complaint summaries in cluster")
    suggested_root_cause: str | None = None
    historical_pattern: str | None = None


class ClusterMergeRequest(BaseModel):
    """Request to merge two clusters."""
    source_cluster_id: str
    target_cluster_id: str
    reason: str = Field(..., min_length=5, max_length=200)


class ClusterMergeResponse(BaseModel):
    """Response after merging clusters."""
    merged_cluster_id: str
    complaint_count: int
    message: str


# ------------------------------------------------------------------
# Historical Match Schemas
# ------------------------------------------------------------------

class HistoricalMatch(BaseModel):
    """A historical case that matches the current cluster."""
    case_id: str
    title: str
    similarity: float = Field(..., ge=0, le=100, description="Similarity percentage 0-100")
    summary: str
    root_cause: str
    resolved_in_days: int
    contractor: str
    complaint_count: int
    dominant_type: str


class HistoricalMatchResponse(BaseModel):
    """Response with historical matches for a cluster."""
    cluster_id: str
    matches: list[HistoricalMatch]
    top_match_summary: Optional[str] = Field(
        None, 
        description="Human-readable summary of the best match"
    )


class HistoricalCaseDetail(BaseModel):
    """Full details of a historical case."""
    case_id: str
    title: str
    summary: str
    root_cause: str
    resolved_in_days: int
    contractor: str
    complaint_count: int
    dominant_type: str
    ward_id: str
    lessons_learned: str
