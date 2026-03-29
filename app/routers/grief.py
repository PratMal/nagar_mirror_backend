"""
Grief Router — Grief Score calculations, leaderboard, and moral alerts.

Grief Score = f(days, severity, type, zone, population, season)
Uses the canonical formula from app/utils/grief.py

Endpoints:
  GET  /api/grief/score/{complaint_id}  → Get grief score for a complaint
  GET  /api/grief/ward/{ward_id}        → Get aggregated grief for a ward
  GET  /api/grief/leaderboard           → Ward leaderboard by grief scores
  GET  /api/grief/alerts                → Active moral alerts
  POST /api/grief/alerts/{id}/respond   → Respond to a moral alert
"""
from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.complaint import Complaint, ComplaintStatus
from app.utils.auth import get_current_user, require_officer, generate_id
from app.utils.grief import calculate_grief_score
from app.redis_client import get_value, set_value
from app.schemas.grief import (
    GriefScoreResponse, WardGriefSummary, 
    LeaderboardEntry, LeaderboardResponse,
    MoralAlert, AlertsResponse,
    AlertRespondRequest, AlertRespondResponse,
)
import json
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/grief", tags=["Grief & Alerts"])

# Grief threshold for moral alerts
GRIEF_THRESHOLD = 50.0
AFFECTED_POP_DEFAULT = 100


def get_days_open(filed_at: datetime) -> int:
    """Calculate days since complaint was filed."""
    if not filed_at:
        return 0
    now = datetime.now(timezone.utc)
    if filed_at.tzinfo is None:
        filed_at = filed_at.replace(tzinfo=timezone.utc)
    delta = now - filed_at
    return max(1, delta.days)


# ---------------------------------------------------------------------------
# GET /grief/score/{complaint_id} — Single complaint grief score
# ---------------------------------------------------------------------------
@router.get("/score/{complaint_id}", response_model=GriefScoreResponse)
async def get_grief_score(
    complaint_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get current grief score for a complaint."""
    result = await db.execute(
        select(Complaint).where(Complaint.complaint_id == complaint_id)
    )
    complaint = result.scalar_one_or_none()
    
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    
    days_open = get_days_open(complaint.filed_at)
    grief = calculate_grief_score(
        days_unresolved=days_open,
        severity=complaint.severity,
        complaint_type=complaint.complaint_type,
    )
    
    return GriefScoreResponse(
        complaint_id=complaint_id,
        grief_score=grief,
        severity=complaint.severity,
        days_open=days_open,
        affected_population=AFFECTED_POP_DEFAULT,
        threshold_crossed=grief >= GRIEF_THRESHOLD,
        computed_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# GET /grief/ward/{ward_id} — Aggregated ward grief
# ---------------------------------------------------------------------------
@router.get("/ward/{ward_id}", response_model=WardGriefSummary)
async def get_ward_grief(
    ward_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Get aggregated grief metrics for a ward."""
    # Get all active complaints for this ward
    active_statuses = [ComplaintStatus.filed, ComplaintStatus.assigned, ComplaintStatus.in_progress, ComplaintStatus.disputed]
    
    result = await db.execute(
        select(Complaint).where(
            Complaint.ward_id == ward_id,
            Complaint.status.in_(active_statuses)
        )
    )
    complaints = result.scalars().all()
    
    if not complaints:
        return WardGriefSummary(
            ward_id=ward_id,
            total_grief=0.0,
            avg_grief=0.0,
            max_grief=0.0,
            complaint_count=0,
            critical_count=0,
            computed_at=datetime.now(timezone.utc),
        )
    
    grief_scores = []
    for c in complaints:
        days = get_days_open(c.filed_at)
        grief = calculate_grief_score(
            days_unresolved=days,
            severity=c.severity,
            complaint_type=c.complaint_type,
        )
        grief_scores.append(grief)
    
    critical = sum(1 for g in grief_scores if g >= GRIEF_THRESHOLD)
    
    return WardGriefSummary(
        ward_id=ward_id,
        total_grief=round(sum(grief_scores), 2),
        avg_grief=round(sum(grief_scores) / len(grief_scores), 2),
        max_grief=max(grief_scores),
        complaint_count=len(complaints),
        critical_count=critical,
        computed_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# GET /grief/leaderboard — Ward leaderboard
# ---------------------------------------------------------------------------
@router.get("/leaderboard", response_model=LeaderboardResponse)
async def get_leaderboard(
    limit: int = Query(default=10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Get ward leaderboard ranked by total grief scores (highest first)."""
    active_statuses = [ComplaintStatus.filed, ComplaintStatus.assigned, ComplaintStatus.in_progress, ComplaintStatus.disputed]
    
    # Get all active complaints grouped by ward
    result = await db.execute(
        select(Complaint).where(Complaint.status.in_(active_statuses))
    )
    complaints = result.scalars().all()
    
    # Aggregate by ward
    ward_data: dict[str, dict] = {}
    for c in complaints:
        if c.ward_id not in ward_data:
            ward_data[c.ward_id] = {"grief_scores": [], "count": 0}
        days = get_days_open(c.filed_at)
        grief = calculate_grief_score(
            days_unresolved=days,
            severity=c.severity,
            complaint_type=c.complaint_type,
        )
        ward_data[c.ward_id]["grief_scores"].append(grief)
        ward_data[c.ward_id]["count"] += 1
    
    # Build leaderboard entries
    entries = []
    for ward_id, data in ward_data.items():
        scores = data["grief_scores"]
        entries.append({
            "ward_id": ward_id,
            "total_grief": sum(scores),
            "complaint_count": data["count"],
            "critical_count": sum(1 for g in scores if g >= GRIEF_THRESHOLD),
        })
    
    # Sort by total grief (worst first)
    entries.sort(key=lambda x: x["total_grief"], reverse=True)
    
    # Add ranks and create response
    leaderboard = []
    for i, entry in enumerate(entries[:limit]):
        leaderboard.append(LeaderboardEntry(
            rank=i + 1,
            ward_id=entry["ward_id"],
            ward_name=None,  # Would come from ward table
            total_grief=round(entry["total_grief"], 2),
            complaint_count=entry["complaint_count"],
            critical_count=entry["critical_count"],
            trend="stable",  # Would compare with yesterday
        ))
    
    return LeaderboardResponse(
        entries=leaderboard,
        computed_at=datetime.now(timezone.utc),
        total_wards=len(ward_data),
    )


# ---------------------------------------------------------------------------
# GET /grief/alerts — Active moral alerts
# ---------------------------------------------------------------------------
@router.get("/alerts", response_model=AlertsResponse)
async def get_alerts(
    ward_id: str | None = Query(default=None),
    unacknowledged_only: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    """Get active moral alerts for complaints that crossed grief threshold."""
    active_statuses = [ComplaintStatus.filed, ComplaintStatus.assigned, ComplaintStatus.in_progress, ComplaintStatus.disputed]
    
    query = select(Complaint).where(Complaint.status.in_(active_statuses))
    if ward_id:
        query = query.where(Complaint.ward_id == ward_id)
    
    result = await db.execute(query)
    complaints = result.scalars().all()
    
    alerts = []
    for c in complaints:
        days = get_days_open(c.filed_at)
        grief = calculate_grief_score(
            days_unresolved=days,
            severity=c.severity,
            complaint_type=c.complaint_type,
        )
        
        if grief >= GRIEF_THRESHOLD:
            # Check if already acknowledged in Redis
            ack_key = f"alert:ack:{c.complaint_id}"
            ack_data = await get_value(ack_key)
            acknowledged = ack_data is not None
            
            if unacknowledged_only and acknowledged:
                continue
            
            ack_info = json.loads(ack_data) if ack_data else {}
            
            alerts.append(MoralAlert(
                alert_id=f"ALERT_{c.complaint_id}",
                complaint_id=c.complaint_id,
                ward_id=c.ward_id,
                grief_score=grief,
                threshold=GRIEF_THRESHOLD,
                complaint_type=c.complaint_type,
                description=c.description[:200] if c.description else "",
                days_open=days,
                affected_population=AFFECTED_POP_DEFAULT,
                ai_narrative=None,  # Generated on demand
                triggered_at=c.filed_at or datetime.now(timezone.utc),
                acknowledged=acknowledged,
                acknowledged_by=ack_info.get("by"),
                acknowledged_at=datetime.fromisoformat(ack_info["at"]) if ack_info.get("at") else None,
            ))
    
    # Sort by grief score (highest first)
    alerts.sort(key=lambda x: x.grief_score, reverse=True)
    
    return AlertsResponse(
        alerts=alerts[:20],  # Limit to 20
        total=len(alerts),
        unacknowledged=sum(1 for a in alerts if not a.acknowledged),
    )


# ---------------------------------------------------------------------------
# POST /grief/alerts/{alert_id}/respond — Respond to alert
# ---------------------------------------------------------------------------
@router.post("/alerts/{alert_id}/respond", response_model=AlertRespondResponse)
async def respond_to_alert(
    alert_id: str,
    request: AlertRespondRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    """Acknowledge and respond to a moral alert."""
    # Extract complaint_id from alert_id
    complaint_id = alert_id.replace("ALERT_", "")
    
    # Verify complaint exists
    result = await db.execute(
        select(Complaint).where(Complaint.complaint_id == complaint_id)
    )
    complaint = result.scalar_one_or_none()
    
    if not complaint:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    # Store acknowledgment in Redis
    ack_key = f"alert:ack:{complaint_id}"
    now = datetime.now(timezone.utc)
    ack_data = {
        "by": current_user["sub"],
        "at": now.isoformat(),
        "action": request.action_taken,
        "note": request.response_note,
    }
    await set_value(ack_key, json.dumps(ack_data), ttl_seconds=86400 * 30)  # 30 days
    
    logger.info("Alert %s acknowledged by %s: %s", alert_id, current_user["sub"], request.action_taken)
    
    return AlertRespondResponse(
        alert_id=alert_id,
        status=request.action_taken,
        responded_at=now,
        message=f"Alert acknowledged. Action: {request.action_taken}",
    )
