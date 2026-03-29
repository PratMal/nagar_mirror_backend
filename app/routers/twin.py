from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.utils.auth import get_current_user, require_officer
from app.utils.trust_ledger import append_ledger_entry
from app.schemas.twin import (
    NodesResponse, NodeDetail,
    MorningBrief, BriefAcknowledgeRequest, BriefAcknowledgeResponse,
)
from app.services import twin_service

router = APIRouter()


# ------------------------------------------------------------------
# GET /api/twin/nodes — Get all nodes for Mapbox map
# ------------------------------------------------------------------

@router.get("/nodes", response_model=NodesResponse)
async def get_nodes(
    ward: str = Query(..., description="Ward ID to fetch nodes for"),
    current_user: dict = Depends(get_current_user),
):
    """
    Get all infrastructure nodes for a ward with health scores.
    Used by the officer dashboard Mapbox map to render the city twin.
    
    Node color on map = health_score (green > 70, amber 40-70, red < 40)
    """
    return await twin_service.get_nodes_for_ward(ward)


# ------------------------------------------------------------------
# GET /api/twin/nodes/{node_id} — Get single node detail
# ------------------------------------------------------------------

@router.get("/nodes/{node_id}", response_model=NodeDetail)
async def get_node(
    node_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Get full detail for a single infrastructure node.
    Includes cascade chain showing downstream failure risks.
    
    Called when officer clicks a node on the map.
    """
    node = await twin_service.get_node_detail(node_id)
    
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    
    return node


# ------------------------------------------------------------------
# GET /api/twin/brief — Get today's morning health brief
# ------------------------------------------------------------------

@router.get("/brief", response_model=MorningBrief)
async def get_brief(
    ward: str = Query(..., description="Ward ID"),
    current_user: dict = Depends(require_officer),
):
    """
    Get today's Morning Health Brief.
    
    Three sections:
    - Immediate Attention: nodes requiring action in 24-48 hours
    - Monitoring: nodes to watch closely
    - Resolved Since Yesterday: good news
    
    Opens automatically when officer logs in before 10am.
    """
    return await twin_service.get_morning_brief(ward)


# ------------------------------------------------------------------
# POST /api/twin/brief/acknowledge — Officer acknowledges brief
# ------------------------------------------------------------------

@router.post("/brief/acknowledge", response_model=BriefAcknowledgeResponse)
async def acknowledge_brief(
    data: BriefAcknowledgeRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    """
    Officer acknowledges they have read the morning brief.
    Creates Trust Ledger entry — officer is now on record as informed.
    
    This is important for accountability: if a node in "Immediate Attention"
    fails later that day, the ledger shows the officer was warned.
    """
    acknowledged_at = datetime.now(timezone.utc)
    
    await append_ledger_entry(
        db=db,
        action_type="brief_acknowledged",
        actor_id=current_user["sub"],
        actor_role=current_user["role"],
        entity_id=data.brief_id,
        entity_type="brief",
        metadata={
            "acknowledged_at": acknowledged_at.isoformat(),
        }
    )
    
    return BriefAcknowledgeResponse(
        message="Brief acknowledged",
        acknowledged_at=acknowledged_at,
    )
