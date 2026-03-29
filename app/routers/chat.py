"""
Chat Router — AI Q&A for officers using Gemini.

Endpoint:
  POST /api/chat  → Ask questions about complaints, infrastructure, etc.
"""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.complaint import Complaint, ComplaintStatus
from app.utils.auth import require_officer
from app.config import settings
from app.demo_data import DEMO_NODES
import google.generativeai as genai
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["AI Chat"])

_model = None


def _get_model():
    """Lazy init Gemini model."""
    global _model
    if _model is None:
        if not settings.gemini_api_key:
            return None
        genai.configure(api_key=settings.gemini_api_key)
        _model = genai.GenerativeModel("gemini-3-flash-preview")
    return _model


class ChatRequest(BaseModel):
    """Chat request."""
    message: str = Field(..., min_length=3, max_length=1000)
    ward_id: str | None = None
    context: str | None = Field(default=None, description="Additional context")


class ChatResponse(BaseModel):
    """Chat response."""
    response: str
    sources: list[str] = []
    generated_at: datetime


async def _get_ward_context(db: AsyncSession, ward_id: str | None) -> str:
    """Build context from database for the AI."""
    context_parts = []
    
    # Get complaint stats
    if ward_id:
        result = await db.execute(
            select(func.count(Complaint.complaint_id)).where(
                Complaint.ward_id == ward_id,
                Complaint.status.in_([ComplaintStatus.filed, ComplaintStatus.assigned, ComplaintStatus.in_progress])
            )
        )
        active_count = result.scalar() or 0
        context_parts.append(f"Ward {ward_id} has {active_count} active complaints.")
    
    # Get critical nodes
    critical = [n for n in DEMO_NODES if n.get("health_score", 100) < 40][:5]
    if critical:
        node_info = ", ".join([f"{n.get('name', 'Unknown')} ({n.get('health_score')}%)" for n in critical])
        context_parts.append(f"Critical infrastructure nodes: {node_info}")
    
    return " ".join(context_parts)


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(require_officer),
):
    """
    Ask questions about the municipal system.
    
    Examples:
    - "What are the top issues in W7?"
    - "How many drainage complaints are pending?"
    - "Which infrastructure needs attention?"
    """
    model = _get_model()
    
    # Build context
    db_context = await _get_ward_context(db, request.ward_id)
    
    if not model:
        # Fallback without Gemini
        return ChatResponse(
            response=f"AI is unavailable. Context: {db_context}",
            sources=["database"],
            generated_at=datetime.now(timezone.utc),
        )
    
    # Build prompt
    system_context = f"""You are NagarMirror AI assistant for municipal officers.
Current data: {db_context}
{request.context or ''}

Answer concisely in 2-3 sentences. Be helpful and actionable."""

    prompt = f"{system_context}\n\nOfficer question: {request.message}"
    
    try:
        response = await model.generate_content_async(prompt)
        answer = response.text.strip()
    except Exception as e:
        logger.error("Gemini chat failed: %s", e)
        answer = f"I couldn't process that request. Here's what I know: {db_context}"
    
    return ChatResponse(
        response=answer,
        sources=["gemini", "database"],
        generated_at=datetime.now(timezone.utc),
    )
