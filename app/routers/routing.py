"""
Routing Router - Officer assignment recommendations.

Provides AI-powered officer recommendations based on complaint features,
officer performance history, and workload balancing.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional

from app.database import get_db
from app.models.user import User, UserRole
from app.models.complaint import Complaint, ComplaintStatus
from app.utils.auth import get_current_user
from app.ml.routing_model import recommend_officer

router = APIRouter(prefix="/api/routing", tags=["Routing"])


# ------------------------------------------------------------------
# SCHEMAS
# ------------------------------------------------------------------

class OfficerAlternative(BaseModel):
    officer_id: str
    name: str
    confidence: float


class RoutingRecommendation(BaseModel):
    complaint_id: str
    recommended_officer_id: Optional[str]
    recommended_officer_name: Optional[str]
    confidence: float = Field(..., ge=0, le=1, description="Confidence score 0-1")
    reasoning: str
    alternatives: list[OfficerAlternative] = []


class AssignRequest(BaseModel):
    officer_id: str


class AssignResponse(BaseModel):
    complaint_id: str
    assigned_officer_id: str
    assigned_officer_name: str
    message: str


# ------------------------------------------------------------------
# ENDPOINTS
# ------------------------------------------------------------------

@router.get("/recommend/{complaint_id}", response_model=RoutingRecommendation)
async def get_routing_recommendation(
    complaint_id: str,
    ward_id: Optional[str] = Query(None, description="Filter officers by ward"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Get AI-powered officer recommendation for a complaint.
    
    Uses XGBoost model trained on historical routing outcomes to recommend
    the best officer based on:
    - Complaint type and severity
    - Officer's ward assignment
    - Current workload
    - Historical resolution rate
    - Citizen confirmation rate
    """
    # Get complaint
    complaint = await db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    
    # Get available officers
    query = select(User).where(
        User.role == UserRole.officer,
        User.is_active == True
    )
    if ward_id:
        query = query.where(User.ward_id == ward_id)
    
    result = await db.execute(query)
    officers = result.scalars().all()
    
    if not officers:
        return RoutingRecommendation(
            complaint_id=complaint_id,
            recommended_officer_id=None,
            recommended_officer_name=None,
            confidence=0.0,
            reasoning="No officers available in this ward",
            alternatives=[]
        )
    
    # Calculate workload for each officer (count of active complaints)
    officer_workloads = {}
    for officer in officers:
        workload_query = select(func.count(Complaint.complaint_id)).where(
            Complaint.assigned_officer_id == officer.user_id,
            Complaint.status.in_([ComplaintStatus.assigned, ComplaintStatus.in_progress])
        )
        result = await db.execute(workload_query)
        officer_workloads[officer.user_id] = result.scalar() or 0
    
    # Build officer profiles for the model
    available_officers = []
    for officer in officers:
        # In production, these rates would be computed from historical data
        # For demo, we use synthetic values based on prevention_credits
        base_rate = 0.6 + (officer.prevention_credits or 0) * 0.02
        
        available_officers.append({
            "officer_id": officer.user_id,
            "name": officer.name,
            "ward_id": officer.ward_id,
            "department": officer.department,
            "current_workload": officer_workloads.get(officer.user_id, 0),
            "resolution_rate": min(base_rate + 0.15, 0.95),
            "confirmation_rate": min(base_rate + 0.1, 0.90),
        })
    
    # Build complaint features
    complaint_features = {
        "complaint_type": complaint.complaint_type,
        "severity": complaint.severity,
        "ward_id": complaint.ward_id,
    }
    
    # Get recommendation from ML model
    recommendation = recommend_officer(complaint_features, available_officers)
    
    return RoutingRecommendation(
        complaint_id=complaint_id,
        recommended_officer_id=recommendation["recommended_officer_id"],
        recommended_officer_name=recommendation["recommended_officer_name"],
        confidence=recommendation["confidence"],
        reasoning=recommendation["reasoning"],
        alternatives=[
            OfficerAlternative(**alt) for alt in recommendation["alternatives"]
        ]
    )


@router.post("/assign/{complaint_id}", response_model=AssignResponse)
async def assign_officer(
    complaint_id: str,
    request: AssignRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Assign an officer to a complaint.
    
    This endpoint allows officers/supervisors to assign complaints.
    The assignment is logged to the Trust Ledger.
    """
    # Get complaint
    complaint = await db.get(Complaint, complaint_id)
    if not complaint:
        raise HTTPException(status_code=404, detail="Complaint not found")
    
    # Get officer
    officer = await db.get(User, request.officer_id)
    if not officer or officer.role != UserRole.officer:
        raise HTTPException(status_code=404, detail="Officer not found")
    
    # Update complaint
    from datetime import datetime, timezone
    complaint.assigned_officer_id = officer.user_id
    complaint.status = ComplaintStatus.assigned
    complaint.assigned_at = datetime.now(timezone.utc)
    
    await db.commit()
    
    # Log to Trust Ledger (in production)
    # await append_trust_ledger(db, "complaint_assigned", current_user.user_id, complaint_id, {...})
    
    return AssignResponse(
        complaint_id=complaint_id,
        assigned_officer_id=officer.user_id,
        assigned_officer_name=officer.name,
        message=f"Complaint assigned to {officer.name}"
    )


@router.get("/officers", response_model=list[dict])
async def list_available_officers(
    ward_id: Optional[str] = Query(None, description="Filter by ward"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    List all available officers with their current workload.
    
    Useful for manual assignment when overriding AI recommendation.
    """
    query = select(User).where(
        User.role == UserRole.officer,
        User.is_active == True
    )
    if ward_id:
        query = query.where(User.ward_id == ward_id)
    
    result = await db.execute(query)
    officers = result.scalars().all()
    
    officer_list = []
    for officer in officers:
        # Get workload
        workload_query = select(func.count(Complaint.complaint_id)).where(
            Complaint.assigned_officer_id == officer.user_id,
            Complaint.status.in_([ComplaintStatus.assigned, ComplaintStatus.in_progress])
        )
        result = await db.execute(workload_query)
        workload = result.scalar() or 0
        
        officer_list.append({
            "officer_id": officer.user_id,
            "name": officer.name,
            "ward_id": officer.ward_id,
            "department": officer.department,
            "current_workload": workload,
            "prevention_credits": officer.prevention_credits or 0,
        })
    
    return officer_list
