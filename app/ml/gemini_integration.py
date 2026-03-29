"""
Gemini API integration for NagarMirror.
Handles voice extraction, moral alerts, and morning briefs.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import google.generativeai as genai

from app.config import settings

logger = logging.getLogger(__name__)

# Configure Gemini with API key from settings
_model = None


def _get_model():
    """Lazy initialization of Gemini model."""
    global _model
    if _model is None:
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY not configured")
        genai.configure(api_key=settings.gemini_api_key)
        _model = genai.GenerativeModel("gemini-3-flash-preview")
    return _model


def _parse_json_response(text: str) -> dict:
    """Extract JSON from Gemini response, handling markdown code blocks."""
    # Try to find JSON in code block
    match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if match:
        text = match.group(1)
    # Clean up and parse
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        logger.warning("Failed to parse Gemini response as JSON: %s", text[:200])
        return {}


async def extract_complaint_from_voice(
    transcript: str, lat: float, lng: float
) -> dict[str, Any]:
    """
    Extract structured complaint info from voice transcript.
    
    Returns:
        {
            "type": "drainage|roads|electricity|waste|health|encroachment|safety|civic",
            "subtype": "specific complaint",
            "duration": "how long problem existed",
            "severity": 1-5,
            "description": "clean English summary"
        }
    """
    prompt = f"""
Extract complaint information from this citizen's spoken complaint.
Transcript: "{transcript}"
GPS: {lat}, {lng}

Return ONLY a JSON object with these fields:
- type: one of [drainage, roads, electricity, waste, health, encroachment, safety, civic]
- subtype: specific complaint (e.g. "blocked drain")
- duration: how long the problem has existed (e.g. "1 week")
- severity: 1-5 integer
- description: clean English summary
"""
    try:
        model = _get_model()
        response = await model.generate_content_async(prompt)
        return _parse_json_response(response.text)
    except Exception as e:
        logger.error("Gemini voice extraction failed: %s", e)
        # Return a default structure
        return {
            "type": "civic",
            "subtype": "general complaint",
            "duration": "unknown",
            "severity": 3,
            "description": transcript[:200],
        }


async def generate_moral_alert(
    complaint: dict, grief_score: float, affected_population: int
) -> str:
    """
    Generate a human moral alert for supervisors when grief score crosses threshold.
    """
    prompt = f"""
Write a firm, human moral alert for a municipal supervisor.
Problem: {complaint.get('type', 'civic')} at {complaint.get('location', 'unknown location')}
Unresolved for: {complaint.get('days_open', 0)} days
Grief Score: {grief_score} (critical threshold crossed)
Affected: ~{affected_population} people
Near: {complaint.get('sensitive_zone', 'residential area')}

Write 3 sentences. Be specific. Be human. Not a system alert — a moral call to action.
"""
    try:
        model = _get_model()
        response = await model.generate_content_async(prompt)
        return response.text.strip()
    except Exception as e:
        logger.error("Gemini moral alert failed: %s", e)
        return (
            f"URGENT: A {complaint.get('type', 'civic')} issue has been unresolved for "
            f"{complaint.get('days_open', 0)} days, affecting approximately {affected_population} citizens. "
            f"The grief score of {grief_score} indicates significant community distress. Immediate attention required."
        )


async def generate_morning_brief(
    critical_nodes: list[dict],
    monitoring_nodes: list[dict],
    resolved_yesterday: list[dict],
) -> str:
    """
    Generate the daily morning brief for officers.
    """
    prompt = f"""
Write a morning health brief for a municipal officer. Professional, scannable.

IMMEDIATE ATTENTION nodes: {json.dumps(critical_nodes[:5], default=str)}
MONITORING nodes: {json.dumps(monitoring_nodes[:5], default=str)}
RESOLVED yesterday: {json.dumps(resolved_yesterday[:5], default=str)}

Format: Three sections with headers. Each item one sentence. Total under 200 words.
"""
    try:
        model = _get_model()
        response = await model.generate_content_async(prompt)
        return response.text.strip()
    except Exception as e:
        logger.error("Gemini morning brief failed: %s", e)
        # Return a structured fallback
        critical_count = len(critical_nodes)
        monitoring_count = len(monitoring_nodes)
        resolved_count = len(resolved_yesterday)
        return f"""## IMMEDIATE ATTENTION ({critical_count} nodes)
Critical infrastructure requires urgent inspection today.

## MONITORING ({monitoring_count} nodes)
These nodes show declining health trends and should be watched.

## RESOLVED YESTERDAY ({resolved_count} items)
Good progress on maintenance and complaint resolution.
"""
