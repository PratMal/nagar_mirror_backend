"""
Voice router — Extract structured complaints from voice transcripts.

Endpoints:
  POST /api/voice/extract → Extract complaint info from voice transcript
"""
from fastapi import APIRouter, HTTPException
from app.schemas.voice import VoiceExtractRequest, VoiceExtractResponse
from app.ml.gemini_integration import extract_complaint_from_voice
from app.config import settings
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/voice", tags=["Voice"])


def _estimate_ward_from_gps(lat: float, lng: float) -> str | None:
    """
    Estimate ward ID from GPS coordinates.
    In production, this would use a spatial lookup against ward boundaries.
    For demo, return W7 (Connaught Place) for Delhi coordinates.
    """
    # Delhi bounds roughly: 28.4-28.9 lat, 76.8-77.4 lng
    if 28.4 <= lat <= 28.9 and 76.8 <= lng <= 77.4:
        # Connaught Place area
        if 28.62 <= lat <= 28.65 and 77.20 <= lng <= 77.24:
            return "W7"  # Connaught Place
        return "W7"  # Default to W7 for demo
    return None


@router.post("/extract", response_model=VoiceExtractResponse)
async def extract_voice_complaint(request: VoiceExtractRequest):
    """
    Extract structured complaint information from a voice transcript.
    
    The Citizen PWA records voice, transcribes it locally (or via Speech API),
    then sends the transcript here to extract:
    - Complaint type (drainage, roads, etc.)
    - Severity (1-5)
    - Clean description
    
    This pre-fills the complaint form so citizen just reviews and submits.
    """
    # Check if Gemini is configured
    if not settings.gemini_api_key:
        logger.warning("Gemini API key not configured, using fallback extraction")
        # Fallback: basic keyword extraction
        return _fallback_extraction(request)
    
    try:
        # Call Gemini for intelligent extraction
        result = await extract_complaint_from_voice(
            transcript=request.transcript,
            lat=request.lat,
            lng=request.lng,
        )
        
        # Ensure all required fields are present
        response = VoiceExtractResponse(
            type=result.get("type", "civic"),
            subtype=result.get("subtype", "general complaint"),
            duration=result.get("duration", "unknown"),
            severity=min(5, max(1, result.get("severity", 3))),
            description=result.get("description", request.transcript[:200]),
            suggested_ward_id=_estimate_ward_from_gps(request.lat, request.lng),
            confidence=0.85 if result.get("type") else 0.5,
        )
        
        logger.info("Voice extraction: type=%s, severity=%d", response.type, response.severity)
        return response
        
    except Exception as e:
        logger.error("Voice extraction failed: %s", e)
        # Return fallback instead of error
        return _fallback_extraction(request)


def _fallback_extraction(request: VoiceExtractRequest) -> VoiceExtractResponse:
    """
    Fallback extraction using simple keyword matching.
    Used when Gemini is unavailable.
    """
    transcript_lower = request.transcript.lower()
    
    # Simple keyword matching
    type_keywords = {
        "drainage": ["drain", "water", "flood", "sewage", "clog", "overflow"],
        "roads": ["road", "pothole", "crack", "pavement", "street", "footpath"],
        "electricity": ["light", "electric", "power", "transformer", "wire", "pole"],
        "waste": ["garbage", "trash", "waste", "dump", "rubbish", "litter"],
        "health": ["hospital", "clinic", "medical", "ambulance", "health"],
        "encroachment": ["encroach", "illegal", "hawker", "occupy", "block"],
        "safety": ["danger", "unsafe", "accident", "risk", "hazard"],
    }
    
    detected_type = "civic"
    for complaint_type, keywords in type_keywords.items():
        if any(kw in transcript_lower for kw in keywords):
            detected_type = complaint_type
            break
    
    # Estimate severity from urgency words
    severity = 3
    if any(word in transcript_lower for word in ["urgent", "emergency", "danger", "critical"]):
        severity = 5
    elif any(word in transcript_lower for word in ["serious", "major", "bad"]):
        severity = 4
    elif any(word in transcript_lower for word in ["minor", "small"]):
        severity = 2
    
    return VoiceExtractResponse(
        type=detected_type,
        subtype=f"{detected_type} issue",
        duration="unknown",
        severity=severity,
        description=request.transcript[:300].strip(),
        suggested_ward_id=_estimate_ward_from_gps(request.lat, request.lng),
        confidence=0.5,  # Lower confidence for fallback
    )
