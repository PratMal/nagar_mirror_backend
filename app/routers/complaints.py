from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.utils.auth import get_current_user, require_officer, require_citizen
from app.schemas.complaint import (
    ComplaintCreate, ComplaintCreateResponse,
    ComplaintDetail, ComplaintListResponse,
    ComplaintResolve, ResolveResponse,
    ComplaintDispute, DisputeResponse,
    ConfirmResponse,
)
from app.services import complaint_service
from app.websocket.manager import manager

router = APIRouter()


# ------------------------------------------------------------------
# POST /api/complaints — File a new complaint
# ------------------------------------------------------------------

@router.post("", response_model=ComplaintCreateResponse, status_code=201)
async def file_complaint(
    data: ComplaintCreate,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_citizen),
):
    result = await complaint_service.file_complaint(
        db=db,
        data=data,
        citizen_id=current_user["sub"],
    )

    # Push real-time event to all officers watching this ward
    # This fires AFTER the complaint is saved — officer sees it in <3 seconds
    await manager.broadcast_to_ward(data.ward_id, result["_ws_payload"])

    return ComplaintCreateResponse(
        complaint_id=result["complaint_id"],
        status=result["status"],
        message=result["message"],
        tracking_url=result["tracking_url"],
    )


# ------------------------------------------------------------------
# GET /api/complaints/{complaint_id} — Get complaint detail
# ------------------------------------------------------------------

@router.get("/{complaint_id}", response_model=ComplaintDetail)
async def get_complaint(
    complaint_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    complaint = await complaint_service.get_complaint(
        db=db,
        complaint_id=complaint_id,
        requester_id=current_user["sub"],
        requester_role=current_user["role"],
    )

    if not complaint:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Complaint not found"
        )

    return complaint


# ------------------------------------------------------------------
# GET /api/complaints — Officer complaint queue
# ------------------------------------------------------------------

@router.get("", response_model=ComplaintListResponse)
async def list_complaints(
    ward_id: str,
    sort: str = "grief_score",
    status: str = "all",
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    return await complaint_service.get_complaints_for_ward(
        db=db,
        ward_id=ward_id,
        sort=sort,
        status=status,
        page=page,
        page_size=page_size,
    )


# ------------------------------------------------------------------
# PATCH /api/complaints/{complaint_id}/resolve — Officer resolves
# ------------------------------------------------------------------

@router.patch("/{complaint_id}/resolve", response_model=ResolveResponse)
async def resolve_complaint(
    complaint_id: str,
    data: ComplaintResolve,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    result = await complaint_service.resolve_complaint(
        db=db,
        complaint_id=complaint_id,
        officer_id=current_user["sub"],
        resolution_notes=data.resolution_notes,
    )

    if not result:
        raise HTTPException(status_code=404, detail="Complaint not found")

    # Push notification to citizen — prompts them to confirm
    # We need citizen_id for this — fetch it from DB
    from sqlalchemy import select
    from app.models.complaint import Complaint
    complaint_result = await db.execute(
        select(Complaint.citizen_id).where(Complaint.complaint_id == complaint_id)
    )
    citizen_id = complaint_result.scalar_one_or_none()

    if citizen_id:
        await manager.send_to_citizen(citizen_id, {
            "event": "complaint_resolved",
            "complaint_id": complaint_id,
            "message": "Your complaint has been marked resolved. Was it fixed?",
        })

    return result


# ------------------------------------------------------------------
# POST /api/complaints/{complaint_id}/confirm — Citizen confirms
# ------------------------------------------------------------------

@router.post("/{complaint_id}/confirm", response_model=ConfirmResponse)
async def confirm_resolution(
    complaint_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_citizen),
):
    result = await complaint_service.confirm_resolution(
        db=db,
        complaint_id=complaint_id,
        citizen_id=current_user["sub"],
    )

    if not result:
        raise HTTPException(status_code=404, detail="Complaint not found")

    return result


# ------------------------------------------------------------------
# POST /api/complaints/{complaint_id}/dispute — Citizen disputes
# ------------------------------------------------------------------

@router.post("/{complaint_id}/dispute", response_model=DisputeResponse)
async def dispute_resolution(
    complaint_id: str,
    data: ComplaintDispute,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_citizen),
):
    result = await complaint_service.dispute_resolution(
        db=db,
        complaint_id=complaint_id,
        citizen_id=current_user["sub"],
        dispute_reason=data.dispute_reason,
    )

    if not result:
        raise HTTPException(status_code=404, detail="Complaint not found")

    return result