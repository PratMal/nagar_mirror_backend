"""
Strike List Router — Prioritized action list for officers.

Combines:
- Grief scores (citizen suffering)
- Cascade predictions (infrastructure risk)
- SLA deadlines

Endpoints:
  GET  /api/strikelist?ward_id=X  → Get prioritized strike list
  POST /api/strikelist/dispatch   → Mark item as dispatched
"""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.complaint import Complaint, ComplaintStatus
from app.utils.auth import require_officer, generate_id
from app.utils.grief import calculate_grief_score
from app.redis_client import get_value, set_value
from app.demo_data import DEMO_NODES
from app.schemas.strikelist import (
    StrikeItem, StrikeListResponse,
    DispatchRequest, DispatchResponse,
)
from app.routers.grief import get_days_open, GRIEF_THRESHOLD
import json
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/strikelist", tags=["Strike List"])


def _get_critical_nodes(ward_id: str) -> list[dict]:
    """Get infrastructure nodes with health < 40 (critical)."""
    return [
        n for n in DEMO_NODES
        if n.get("health_score", 100) < 40
    ][:10]  # Limit to 10


# ---------------------------------------------------------------------------
# GET /strikelist — Prioritized action list
# ---------------------------------------------------------------------------
@router.get("", response_model=StrikeListResponse)
async def get_strike_list(
    ward_id: str = Query(..., description="Ward ID"),
    limit: int = Query(default=20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    """
    Get prioritized strike list combining complaints and infrastructure risks.
    
    Priority Score = grief_score × 0.6 + cascade_risk × 100 × 0.4
    """
    items: list[StrikeItem] = []
    
    # 1. Get high-grief complaints
    active_statuses = [ComplaintStatus.filed, ComplaintStatus.assigned, ComplaintStatus.in_progress]
    result = await db.execute(
        select(Complaint).where(
            Complaint.ward_id == ward_id,
            Complaint.status.in_(active_statuses)
        )
    )
    complaints = result.scalars().all()
    
    for c in complaints:
        days = get_days_open(c.filed_at)
        grief = calculate_grief_score(
            days_unresolved=days,
            severity=c.severity,
            complaint_type=c.complaint_type,
        )
        
        # Check dispatch status from Redis
        dispatch_key = f"dispatch:{c.complaint_id}"
        dispatch_data = await get_value(dispatch_key)
        status = "dispatched" if dispatch_data else "pending"
        
        priority = grief * 0.6  # Grief contributes 60%
        
        items.append(StrikeItem(
            rank=0,  # Set later
            complaint_id=c.complaint_id,
            node_id=None,
            item_type="complaint",
            description=c.description[:100] if c.description else "",
            location=f"{c.lat:.4f}, {c.lng:.4f}",
            ward_id=c.ward_id,
            priority_score=round(priority, 2),
            grief_score=grief,
            cascade_risk=None,
            days_open=days,
            severity=c.severity,
            recommended_action="Resolve complaint" if grief < GRIEF_THRESHOLD else "URGENT: High grief - immediate action",
            dispatch_status=status,
        ))
    
    # 2. Add critical infrastructure nodes
    critical_nodes = _get_critical_nodes(ward_id)
    for node in critical_nodes:
        node_id = node.get("id", "")
        dispatch_key = f"dispatch:{node_id}"
        dispatch_data = await get_value(dispatch_key)
        status = "dispatched" if dispatch_data else "pending"
        
        health = node.get("health_score", 50)
        cascade_risk = (100 - health) / 100  # 0-1 scale
        priority = cascade_risk * 100 * 0.4  # Cascade contributes 40%
        
        items.append(StrikeItem(
            rank=0,
            complaint_id=None,
            node_id=node_id,
            item_type="infrastructure",
            description=f"{node.get('name', 'Unknown')} - Health: {health}%",
            location=f"{node.get('lat', 0):.4f}, {node.get('lng', 0):.4f}",
            ward_id=ward_id,
            priority_score=round(priority, 2),
            grief_score=None,
            cascade_risk=round(cascade_risk, 2),
            days_open=None,
            severity=None,
            recommended_action="Preventive maintenance" if health > 30 else "CRITICAL: Immediate inspection required",
            dispatch_status=status,
        ))
    
    # Sort by priority (highest first)
    items.sort(key=lambda x: x.priority_score, reverse=True)
    
    # Assign ranks
    for i, item in enumerate(items[:limit]):
        item.rank = i + 1
    
    return StrikeListResponse(
        items=items[:limit],
        total=len(items),
        ward_id=ward_id,
        generated_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# POST /strikelist/dispatch — Mark item as dispatched
# ---------------------------------------------------------------------------
@router.post("/dispatch", response_model=DispatchResponse)
async def dispatch_item(
    request: DispatchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    """Mark a strike list item as dispatched."""
    now = datetime.now(timezone.utc)
    
    # Store dispatch in Redis
    dispatch_key = f"dispatch:{request.item_id}"
    dispatch_data = {
        "by": current_user["sub"],
        "at": now.isoformat(),
        "team": request.team_id,
        "notes": request.notes,
    }
    await set_value(dispatch_key, json.dumps(dispatch_data), ttl_seconds=86400 * 7)  # 7 days
    
    logger.info("Dispatched %s by %s", request.item_id, current_user["sub"])
    
    return DispatchResponse(
        item_id=request.item_id,
        status="dispatched",
        dispatched_at=now,
        message=f"Team dispatched for {request.item_id}",
    )
