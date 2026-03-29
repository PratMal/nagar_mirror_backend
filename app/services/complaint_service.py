from datetime import datetime, timezone, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from app.models.complaint import Complaint, ComplaintStatus
from app.models.user import User
from app.schemas.complaint import (
    ComplaintCreate, ComplaintSummary, ComplaintDetail,
    ComplaintListResponse, ResolveResponse, ConfirmResponse, DisputeResponse
)
from app.utils.trust_ledger import append_ledger_entry
from app.utils.auth import generate_id
from app.utils.grief import calculate_grief_score
from app.redis_client import set_value, get_value
import json


# ------------------------------------------------------------------
# SLA DEADLINES (from Right to Service Act)
# Days allowed per complaint type before breach
# ------------------------------------------------------------------
SLA_DAYS = {
    "Roads & Infrastructure": 15,
    "Water & Drainage": 7,
    "Solid Waste & Sanitation": 3,
    "Electricity & Utilities": 3,
    "Public Health & Environment": 7,
    "Encroachment & Planning": 30,
    "Public Safety & Emergency": 1,     # 24 hours
    "Civic Services & Administration": 30,
    "Other": 15,
}

# Zone sensitivity multipliers for Grief Score
ZONE_SENSITIVITY = {
    "school": 2.5,
    "hospital": 3.0,
    "slum": 2.2,
    "default": 1.0,
}


# ------------------------------------------------------------------
# FILE A NEW COMPLAINT
# ------------------------------------------------------------------

async def file_complaint(
    db: AsyncSession,
    data: ComplaintCreate,
    citizen_id: str,
) -> dict:
    """
    Full pipeline for filing a new complaint:
    1. Generate ID and save to PostgreSQL
    2. Run AI classifier (stub for now — Mrudduni/Arnav will replace)
    3. Calculate initial Grief Score
    4. Cache Grief Score in Redis
    5. Write Trust Ledger entry
    6. Return response (WebSocket push happens in the router)
    """

    complaint_id = generate_id()

    # --- Step 1: AI Classification (stub until Model 1 is ready) ---
    # When Mrudduni/Arnav hand you the classifier, replace this block with:
    #   from app.ml.classifier import classify_complaint
    #   ai_classification = classify_complaint(data.description, data.ward_id)
    ai_classification = {
        "complaint_type": data.complaint_type,
        "severity": data.severity,
        "department": _infer_department(data.complaint_type),
        "entities": [],
        "confidence": 0.0,      # 0.0 = not yet run by real model
    }

    # --- Step 2: Calculate SLA deadline ---
    sla_days = SLA_DAYS.get(data.complaint_type, 15)
    sla_deadline = datetime.now(timezone.utc) + timedelta(days=sla_days)

    # --- Step 3: Calculate initial Grief Score ---
    grief_score = calculate_grief_score(
        days_unresolved=0,
        severity=data.severity,
        complaint_type=data.complaint_type,
    )

    # --- Step 4: Save complaint to PostgreSQL ---
    complaint = Complaint(
        complaint_id=complaint_id,
        description=data.description,
        complaint_type=data.complaint_type,
        severity=data.severity,
        lat=data.lat,
        lng=data.lng,
        ward_id=data.ward_id,
        citizen_id=citizen_id,
        status=ComplaintStatus.filed,
        photo_url=data.photo_url,
        voice_recording_url=data.voice_recording_url,
        ai_classification=ai_classification,
        grief_score=grief_score,
        grief_score_updated_at=datetime.now(timezone.utc),
        sla_deadline=sla_deadline,
    )
    db.add(complaint)
    await db.flush()    # writes to DB within transaction, doesn't commit yet

    # --- Step 5: Cache Grief Score in Redis ---
    await set_value(
        f"grief:score:{complaint_id}",
        str(grief_score),
        # No TTL — cleared only when complaint closes
    )

    # --- Step 6: Write Trust Ledger entry ---
    await append_ledger_entry(
        db=db,
        action_type="complaint_filed",
        actor_id=citizen_id,
        actor_role="citizen",
        entity_id=complaint_id,
        entity_type="complaint",
        metadata={
            "ward_id": data.ward_id,
            "complaint_type": data.complaint_type,
            "severity": data.severity,
        }
    )

    return {
        "complaint_id": complaint_id,
        "status": "filed",
        "message": "Complaint filed successfully",
        "tracking_url": f"/api/complaints/{complaint_id}",
        # This dict is also used by the router to build the WebSocket event
        "_ws_payload": {
            "event": "new_complaint",
            "complaint_id": complaint_id,
            "complaint_type": data.complaint_type,
            "grief_score": grief_score,
            "lat": data.lat,
            "lng": data.lng,
            "severity": data.severity,
        }
    }


# ------------------------------------------------------------------
# GET COMPLAINT DETAIL
# ------------------------------------------------------------------

async def get_complaint(
    db: AsyncSession,
    complaint_id: str,
    requester_id: str,
    requester_role: str,
) -> ComplaintDetail:
    """
    Fetch full complaint detail.
    Citizens can only see their own complaints.
    Officers and supervisors can see all.
    """
    result = await db.execute(
        select(Complaint).where(Complaint.complaint_id == complaint_id)
    )
    complaint = result.scalar_one_or_none()

    if not complaint:
        return None

    # Citizens can only see their own complaints
    if requester_role == "citizen" and complaint.citizen_id != requester_id:
        return None

    # Fetch officer name if assigned
    officer_name = None
    if complaint.assigned_officer_id:
        officer_result = await db.execute(
            select(User.name).where(User.user_id == complaint.assigned_officer_id)
        )
        officer_name = officer_result.scalar_one_or_none()

    # Get fresh Grief Score from Redis (more up to date than DB)
    cached_grief = await get_value(f"grief:score:{complaint_id}")
    grief_score = float(cached_grief) if cached_grief else complaint.grief_score

    return ComplaintDetail(
        complaint_id=complaint.complaint_id,
        description=complaint.description,
        complaint_type=complaint.complaint_type,
        severity=complaint.severity,
        status=complaint.status.value,
        lat=complaint.lat,
        lng=complaint.lng,
        ward_id=complaint.ward_id,
        photo_url=complaint.photo_url,
        voice_recording_url=complaint.voice_recording_url,
        filed_at=complaint.filed_at,
        assigned_at=complaint.assigned_at,
        resolved_at=complaint.resolved_at,
        citizen_id=complaint.citizen_id,
        assigned_officer_id=complaint.assigned_officer_id,
        assigned_officer_name=officer_name,
        grief_score=grief_score,
        ai_classification=complaint.ai_classification,
        dna_cluster_id=complaint.dna_cluster_id,
        historical_match=complaint.historical_match,
        cascade_chain=complaint.cascade_chain,
    )


# ------------------------------------------------------------------
# GET COMPLAINT LIST (Officer Queue)
# ------------------------------------------------------------------

async def get_complaints_for_ward(
    db: AsyncSession,
    ward_id: str,
    sort: str = "grief_score",
    status: str = "all",
    page: int = 1,
    page_size: int = 20,
) -> ComplaintListResponse:
    """
    Paginated complaint list for officer dashboard queue.
    Sorted by grief_score by default (highest suffering first).
    """
    query = select(Complaint).where(Complaint.ward_id == ward_id)

    # Filter by status
    if status != "all":
        query = query.where(Complaint.status == status)
    else:
        # "all active" means exclude closed complaints
        query = query.where(Complaint.status != ComplaintStatus.closed)

    # Sort
    if sort == "grief_score":
        query = query.order_by(desc(Complaint.grief_score))
    elif sort == "filed_at":
        query = query.order_by(desc(Complaint.filed_at))
    elif sort == "severity":
        query = query.order_by(desc(Complaint.severity))

    # Count total (for pagination)
    count_result = await db.execute(
        select(func.count()).select_from(query.subquery())
    )
    total = count_result.scalar()

    # Apply pagination
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    complaints = result.scalars().all()

    now = datetime.now(timezone.utc)

    summaries = []
    for c in complaints:
        days_open = (now - c.filed_at).days if c.filed_at else 0
        summaries.append(ComplaintSummary(
            complaint_id=c.complaint_id,
            complaint_type=c.complaint_type,
            description_short=c.description[:100],
            status=c.status.value,
            severity=c.severity,
            grief_score=c.grief_score,
            days_open=days_open,
            lat=c.lat,
            lng=c.lng,
            assigned_officer_name=None,     # could join users table if needed
            filed_at=c.filed_at,
            dna_cluster_id=c.dna_cluster_id,
        ))

    return ComplaintListResponse(
        complaints=summaries,
        total=total,
        page=page,
        page_size=page_size,
    )


# ------------------------------------------------------------------
# RESOLVE COMPLAINT
# ------------------------------------------------------------------

async def resolve_complaint(
    db: AsyncSession,
    complaint_id: str,
    officer_id: str,
    resolution_notes: str,
) -> ResolveResponse:
    """
    Officer marks complaint as resolved.
    - Updates DB status
    - Writes Trust Ledger entry
    - Does NOT close the complaint — citizen must confirm first
    - Returns payload for WebSocket push to citizen
    """
    result = await db.execute(
        select(Complaint).where(Complaint.complaint_id == complaint_id)
    )
    complaint = result.scalar_one_or_none()

    if not complaint:
        return None

    resolved_at = datetime.now(timezone.utc)
    complaint.status = ComplaintStatus.resolved
    complaint.resolved_at = resolved_at
    complaint.resolution_notes = resolution_notes
    await db.flush()

    await append_ledger_entry(
        db=db,
        action_type="complaint_resolved",
        actor_id=officer_id,
        actor_role="officer",
        entity_id=complaint_id,
        entity_type="complaint",
        metadata={"resolution_notes": resolution_notes}
    )

    return ResolveResponse(
        complaint_id=complaint_id,
        status="resolved",
        resolved_at=resolved_at,
        message="Citizen notified for confirmation"
    )


# ------------------------------------------------------------------
# CONFIRM RESOLUTION (Citizen)
# ------------------------------------------------------------------

async def confirm_resolution(
    db: AsyncSession,
    complaint_id: str,
    citizen_id: str,
) -> ConfirmResponse:
    """
    Citizen confirms the fix worked.
    - Sets status to CLOSED (the only way to truly close a complaint)
    - Clears Grief Score from Redis
    - Writes Trust Ledger entry
    """
    result = await db.execute(
        select(Complaint).where(
            Complaint.complaint_id == complaint_id,
            Complaint.citizen_id == citizen_id
        )
    )
    complaint = result.scalar_one_or_none()

    if not complaint:
        return None

    complaint.status = ComplaintStatus.closed
    complaint.confirmed_at = datetime.now(timezone.utc)
    await db.flush()

    # Clear from Redis — complaint is done
    from app.redis_client import delete_value
    await delete_value(f"grief:score:{complaint_id}")

    await append_ledger_entry(
        db=db,
        action_type="citizen_confirmed",
        actor_id=citizen_id,
        actor_role="citizen",
        entity_id=complaint_id,
        entity_type="complaint",
        metadata={}
    )

    return ConfirmResponse(
        complaint_id=complaint_id,
        status="closed",
        message="Thank you for confirming"
    )


# ------------------------------------------------------------------
# DISPUTE RESOLUTION (Citizen)
# ------------------------------------------------------------------

async def dispute_resolution(
    db: AsyncSession,
    complaint_id: str,
    citizen_id: str,
    dispute_reason: str,
) -> DisputeResponse:
    """
    Citizen says it's still broken.
    - Re-opens complaint as DISPUTED
    - Grief Score stays active
    - Writes Trust Ledger entry
    """
    result = await db.execute(
        select(Complaint).where(
            Complaint.complaint_id == complaint_id,
            Complaint.citizen_id == citizen_id
        )
    )
    complaint = result.scalar_one_or_none()

    if not complaint:
        return None

    complaint.status = ComplaintStatus.disputed
    complaint.dispute_reason = dispute_reason
    complaint.resolved_at = None    # un-resolve it
    await db.flush()

    await append_ledger_entry(
        db=db,
        action_type="citizen_disputed",
        actor_id=citizen_id,
        actor_role="citizen",
        entity_id=complaint_id,
        entity_type="complaint",
        metadata={"dispute_reason": dispute_reason}
    )

    return DisputeResponse(
        complaint_id=complaint_id,
        status="disputed",
        message="Complaint re-opened and escalated"
    )


# ------------------------------------------------------------------
# INTERNAL HELPERS
# ------------------------------------------------------------------

def _infer_department(complaint_type: str) -> str:
    """Map complaint type to department. Replaced by Model 1 once ready."""
    mapping = {
        "Roads & Infrastructure": "Public Works Department (PWD)",
        "Water & Drainage": "Jal Board",
        "Solid Waste & Sanitation": "Sanitation / Solid Waste Management",
        "Electricity & Utilities": "DISCOM",
        "Public Health & Environment": "Municipal Health Officer",
        "Encroachment & Planning": "Town Planning / Building Dept",
        "Public Safety & Emergency": "Fire Dept / Disaster Management",
        "Civic Services & Administration": "Municipal Corporation Offices",
    }
    return mapping.get(complaint_type, "Municipal Corporation")