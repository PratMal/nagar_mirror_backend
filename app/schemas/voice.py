"""
Voice API schemas for speech-to-complaint extraction.
"""
from pydantic import BaseModel, Field
from typing import Literal


class VoiceExtractRequest(BaseModel):
    """Request to extract complaint from voice transcript."""
    transcript: str = Field(..., min_length=10, max_length=5000, description="Voice transcript text")
    lat: float = Field(..., ge=-90, le=90, description="Latitude of complaint location")
    lng: float = Field(..., ge=-180, le=180, description="Longitude of complaint location")
    language: str = Field(default="en", description="Original language of transcript")


class VoiceExtractResponse(BaseModel):
    """Structured complaint extracted from voice."""
    type: Literal["drainage", "roads", "electricity", "waste", "health", "encroachment", "safety", "civic"]
    subtype: str = Field(..., description="Specific complaint category")
    duration: str = Field(..., description="How long the problem has existed")
    severity: int = Field(..., ge=1, le=5, description="Severity 1-5")
    description: str = Field(..., description="Clean English summary")
    suggested_ward_id: str | None = Field(default=None, description="Suggested ward based on GPS")
    confidence: float = Field(default=0.8, ge=0, le=1, description="Extraction confidence")
