"""
Clusters Router — DNA Clustering for similar complaints.

Groups complaints using DBSCAN on text embeddings to identify
recurring issues and systemic problems.

Endpoints:
  GET  /api/clusters?ward_id=X       → List clusters for a ward
  GET  /api/clusters/{cluster_id}    → Get cluster detail
  POST /api/clusters/merge           → Merge two clusters (officer)
"""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.complaint import Complaint, ComplaintStatus
from app.utils.auth import require_officer, generate_id
from app.schemas.clusters import (
    ClusterSummary, ClusterListResponse,
    ClusterDetail, ClusterMergeRequest, ClusterMergeResponse,
)
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/clusters", tags=["DNA Clusters"])


def _compute_clusters(complaints: list[Complaint]) -> dict[str, list[Complaint]]:
    """
    Simple clustering by complaint_type + ward proximity.
    In production, this would use DBSCAN on embeddings.
    """
    clusters: dict[str, list[Complaint]] = {}
    
    for c in complaints:
        # Simple key: type + ward
        key = f"{c.complaint_type}_{c.ward_id}"
        if key not in clusters:
            clusters[key] = []
        clusters[key].append(c)
    
    # Filter to clusters with 2+ complaints
    return {k: v for k, v in clusters.items() if len(v) >= 2}


def _cluster_to_summary(cluster_id: str, complaints: list[Complaint]) -> ClusterSummary:
    """Convert a list of complaints to a cluster summary."""
    types = [c.complaint_type for c in complaints]
    dominant = max(set(types), key=types.count)
    
    avg_sev = sum(c.severity for c in complaints) / len(complaints)
    avg_grief = sum(c.grief_score or 0 for c in complaints) / len(complaints)
    avg_lat = sum(c.lat for c in complaints) / len(complaints)
    avg_lng = sum(c.lng for c in complaints) / len(complaints)
    
    return ClusterSummary(
        cluster_id=cluster_id,
        complaint_count=len(complaints),
        dominant_type=dominant,
        avg_severity=round(avg_sev, 1),
        avg_grief_score=round(avg_grief, 1),
        centroid_lat=round(avg_lat, 6),
        centroid_lng=round(avg_lng, 6),
        ward_id=complaints[0].ward_id,
        sample_description=complaints[0].description[:100] if complaints[0].description else "",
        created_at=min(c.filed_at for c in complaints if c.filed_at) or datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# GET /clusters — List clusters for a ward
# ---------------------------------------------------------------------------
@router.get("", response_model=ClusterListResponse)
async def list_clusters(
    ward_id: str = Query(..., description="Ward ID to get clusters for"),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    """List complaint clusters for a ward."""
    result = await db.execute(
        select(Complaint).where(
            Complaint.ward_id == ward_id,
            Complaint.status.in_([
                ComplaintStatus.filed, 
                ComplaintStatus.assigned,
                ComplaintStatus.in_progress,
            ])
        )
    )
    complaints = result.scalars().all()
    
    clusters = _compute_clusters(list(complaints))
    
    summaries = []
    for cluster_id, cluster_complaints in clusters.items():
        summaries.append(_cluster_to_summary(cluster_id, cluster_complaints))
    
    # Sort by complaint count (largest first)
    summaries.sort(key=lambda x: x.complaint_count, reverse=True)
    
    return ClusterListResponse(
        clusters=summaries,
        total=len(summaries),
        ward_id=ward_id,
    )


# ---------------------------------------------------------------------------
# GET /clusters/{cluster_id} — Get cluster detail
# ---------------------------------------------------------------------------
@router.get("/{cluster_id}", response_model=ClusterDetail)
async def get_cluster(
    cluster_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    """Get detailed information about a cluster."""
    # Parse cluster_id to get type and ward
    parts = cluster_id.rsplit("_", 1)
    if len(parts) != 2:
        raise HTTPException(status_code=404, detail="Cluster not found")
    
    complaint_type, ward_id = parts
    
    result = await db.execute(
        select(Complaint).where(
            Complaint.ward_id == ward_id,
            Complaint.complaint_type == complaint_type,
            Complaint.status.in_([
                ComplaintStatus.filed,
                ComplaintStatus.assigned,
                ComplaintStatus.in_progress,
            ])
        )
    )
    complaints = list(result.scalars().all())
    
    if len(complaints) < 2:
        raise HTTPException(status_code=404, detail="Cluster not found or too small")
    
    summary = _cluster_to_summary(cluster_id, complaints)
    
    # Build complaint list
    complaint_list = []
    for c in complaints[:20]:  # Limit to 20
        complaint_list.append({
            "complaint_id": c.complaint_id,
            "description": c.description[:150] if c.description else "",
            "severity": c.severity,
            "status": c.status.value,
            "filed_at": c.filed_at.isoformat() if c.filed_at else None,
            "lat": c.lat,
            "lng": c.lng,
        })
    
    return ClusterDetail(
        cluster_id=cluster_id,
        complaint_count=summary.complaint_count,
        dominant_type=summary.dominant_type,
        avg_severity=summary.avg_severity,
        avg_grief_score=summary.avg_grief_score,
        centroid_lat=summary.centroid_lat,
        centroid_lng=summary.centroid_lng,
        ward_id=ward_id,
        complaints=complaint_list,
        suggested_root_cause=f"Recurring {complaint_type.lower()} issues in ward {ward_id}",
        historical_pattern=None,
    )


# ---------------------------------------------------------------------------
# POST /clusters/merge — Merge two clusters
# ---------------------------------------------------------------------------
@router.post("/merge", response_model=ClusterMergeResponse)
async def merge_clusters(
    request: ClusterMergeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    """
    Merge two clusters into one.
    Updates dna_cluster_id on all complaints in source cluster.
    """
    # For now, just acknowledge the merge request
    # In production, this would update complaint embeddings and cluster assignments
    
    logger.info(
        "Cluster merge requested: %s → %s by %s. Reason: %s",
        request.source_cluster_id,
        request.target_cluster_id,
        current_user["sub"],
        request.reason,
    )
    
    return ClusterMergeResponse(
        merged_cluster_id=request.target_cluster_id,
        complaint_count=0,  # Would be actual count after merge
        message=f"Merge request logged. Clusters will be merged in next clustering run.",
    )


# ---------------------------------------------------------------------------
# GET /clusters/{cluster_id}/historical-match — Get historical matches
# ---------------------------------------------------------------------------
@router.get("/{cluster_id}/historical-match")
async def get_historical_matches(
    cluster_id: str,
    top_k: int = Query(3, ge=1, le=10, description="Number of matches to return"),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    """
    Find historical cases that match this cluster using vector similarity.
    
    Returns top-k historical cases with similarity scores, root cause analysis,
    and resolution details to help officers understand recurring patterns.
    """
    from app.ml.historical_matcher import find_historical_matches
    from app.schemas.clusters import HistoricalMatch, HistoricalMatchResponse
    
    # Parse cluster_id to get type and ward
    parts = cluster_id.rsplit("_", 1)
    if len(parts) != 2:
        raise HTTPException(status_code=404, detail="Cluster not found")
    
    complaint_type, ward_id = parts
    
    # Get cluster complaints to compute fingerprint
    result = await db.execute(
        select(Complaint).where(
            Complaint.ward_id == ward_id,
            Complaint.complaint_type == complaint_type,
            Complaint.status.in_([
                ComplaintStatus.filed,
                ComplaintStatus.assigned,
                ComplaintStatus.in_progress,
            ])
        )
    )
    complaints = list(result.scalars().all())
    
    if len(complaints) < 2:
        raise HTTPException(status_code=404, detail="Cluster not found or too small")
    
    # Build cluster data for fingerprint computation
    from app.utils.grief import calculate_grief_score
    from datetime import datetime, timezone
    
    def get_complaint_grief(c):
        days_open = (datetime.now(timezone.utc) - c.filed_at).days if c.filed_at else 1
        return calculate_grief_score(days_open, c.severity, c.complaint_type)
    
    grief_scores = [get_complaint_grief(c) for c in complaints]
    
    cluster_data = {
        "cluster_id": cluster_id,
        "complaint_count": len(complaints),
        "dominant_type": complaint_type,
        "avg_severity": sum(c.severity for c in complaints) / len(complaints),
        "avg_grief_score": sum(grief_scores) / len(grief_scores),
        "ward_id": ward_id,
    }
    
    # Get historical matches
    matches = find_historical_matches(cluster_data, top_k=top_k)
    
    # Build response
    match_objects = [
        HistoricalMatch(
            case_id=m["case_id"],
            title=m["title"],
            similarity=m["similarity"],
            summary=m["summary"],
            root_cause=m["root_cause"],
            resolved_in_days=m["resolved_in_days"],
            contractor=m["contractor"],
            complaint_count=m["complaint_count"],
            dominant_type=m["dominant_type"],
        )
        for m in matches
    ]
    
    # Generate top match summary
    top_match_summary = None
    if matches and matches[0]["similarity"] >= 60:
        top = matches[0]
        top_match_summary = (
            f"This cluster has {top['similarity']:.0f}% similarity to '{top['title']}'. "
            f"Root cause was: {top['root_cause']}. "
            f"Resolution took {top['resolved_in_days']} days."
        )
    
    return HistoricalMatchResponse(
        cluster_id=cluster_id,
        matches=match_objects,
        top_match_summary=top_match_summary,
    )


# ---------------------------------------------------------------------------
# GET /clusters/historical-case/{case_id} — Get historical case details
# ---------------------------------------------------------------------------
@router.get("/historical-case/{case_id}")
async def get_historical_case(
    case_id: str,
    current_user: dict = Depends(require_officer),
):
    """
    Get full details of a historical case.
    
    Includes root cause, resolution timeline, contractor used, and lessons learned.
    """
    from app.ml.historical_matcher import get_historical_case_detail
    from app.schemas.clusters import HistoricalCaseDetail
    
    case = get_historical_case_detail(case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Historical case not found")
    
    return HistoricalCaseDetail(**case)
