"""
Routing Model - XGBoost classifier that recommends officer assignments.

Uses complaint features + officer performance history to recommend 
the best officer for handling each complaint.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# Lazy loaded model
_model = None

FEATURE_NAMES = [
    "complaint_type_idx",
    "severity",
    "ward_match",
    "officer_workload",
    "officer_resolution_rate",
    "officer_confirmation_rate",
    "seasonal_match",
]


def _get_model():
    """Lazy load and train the routing model."""
    global _model
    if _model is None:
        try:
            import xgboost as xgb
            
            # Generate synthetic training data for demo
            np.random.seed(42)
            n = 500
            X = np.random.rand(n, 7)
            # Good matches: low workload + high rates + ward match
            y = (X[:, 2] * 0.2 +  # ward_match
                 (1 - X[:, 3]) * 0.3 +  # low workload is good
                 X[:, 4] * 0.25 +  # high resolution rate
                 X[:, 5] * 0.25)  # high confirmation rate
            y = (y > 0.5).astype(int)  # Binary: good match or not
            
            _model = xgb.XGBClassifier(n_estimators=50, max_depth=3, random_state=42)
            _model.fit(X, y)
            logger.info("Trained routing model")
        except ImportError as e:
            logger.warning("xgboost not installed: %s", e)
    return _model


def recommend_officer(
    complaint_features: dict[str, Any],
    available_officers: list[dict[str, Any]]
) -> dict[str, Any]:
    """
    Recommend best officer for a complaint.
    
    Args:
        complaint_features: {
            "complaint_type": str,
            "severity": int (1-5),
            "ward_id": str,
            "season": str (optional)
        }
        available_officers: list of {
            "officer_id": str,
            "name": str,
            "ward_id": str,
            "department": str,
            "current_workload": int,
            "resolution_rate": float (0-1),
            "confirmation_rate": float (0-1)
        }
    
    Returns:
        {
            "recommended_officer_id": str,
            "recommended_officer_name": str,
            "confidence": float (0-1),
            "reasoning": str,
            "alternatives": list of top 3 alternatives
        }
    """
    if not available_officers:
        return {
            "recommended_officer_id": None,
            "recommended_officer_name": None,
            "confidence": 0.0,
            "reasoning": "No officers available",
            "alternatives": []
        }
    
    model = _get_model()
    complaint_type = complaint_features.get("complaint_type", "Other")
    severity = complaint_features.get("severity", 3)
    target_ward = complaint_features.get("ward_id", "")
    
    # Map complaint type to index
    type_map = {
        "Roads & Infrastructure": 0,
        "Water & Drainage": 1,
        "Solid Waste & Sanitation": 2,
        "Electricity & Utilities": 3,
        "Public Health & Environment": 4,
        "Encroachment & Planning": 5,
        "Public Safety & Emergency": 6,
        "Civic Services & Administration": 7,
    }
    type_idx = type_map.get(complaint_type, 8) / 8.0  # Normalize
    
    scored_officers = []
    
    for officer in available_officers:
        ward_match = 1.0 if officer.get("ward_id") == target_ward else 0.3
        workload = min(officer.get("current_workload", 5), 20) / 20.0
        resolution_rate = officer.get("resolution_rate", 0.7)
        confirmation_rate = officer.get("confirmation_rate", 0.6)
        seasonal_match = 0.5  # Could be enhanced with actual season logic
        
        features = np.array([
            type_idx,
            severity / 5.0,
            ward_match,
            workload,
            resolution_rate,
            confirmation_rate,
            seasonal_match
        ]).reshape(1, -1)
        
        if model is not None:
            try:
                proba = model.predict_proba(features)[0][1]
            except Exception:
                proba = _fallback_score(features[0])
        else:
            proba = _fallback_score(features[0])
        
        # Build reasoning
        reasons = []
        if ward_match == 1.0:
            reasons.append("assigned to same ward")
        if workload < 0.3:
            reasons.append("low current workload")
        if resolution_rate > 0.8:
            reasons.append(f"{int(resolution_rate*100)}% resolution rate")
        if confirmation_rate > 0.8:
            reasons.append(f"{int(confirmation_rate*100)}% citizen confirmation")
        
        scored_officers.append({
            "officer_id": officer["officer_id"],
            "name": officer.get("name", "Unknown"),
            "score": float(proba),
            "reasoning": ", ".join(reasons) if reasons else "general availability"
        })
    
    # Sort by score descending
    scored_officers.sort(key=lambda x: x["score"], reverse=True)
    
    best = scored_officers[0]
    alternatives = scored_officers[1:4] if len(scored_officers) > 1 else []
    
    return {
        "recommended_officer_id": best["officer_id"],
        "recommended_officer_name": best["name"],
        "confidence": round(best["score"], 2),
        "reasoning": best["reasoning"],
        "alternatives": [
            {
                "officer_id": alt["officer_id"],
                "name": alt["name"],
                "confidence": round(alt["score"], 2)
            }
            for alt in alternatives
        ]
    }


def _fallback_score(features: np.ndarray) -> float:
    """Simple weighted fallback when ML model unavailable."""
    # Weights: ward_match=0.3, low_workload=0.3, resolution=0.2, confirmation=0.2
    score = (
        features[2] * 0.3 +  # ward_match
        (1 - features[3]) * 0.3 +  # inverse workload
        features[4] * 0.2 +  # resolution_rate
        features[5] * 0.2  # confirmation_rate
    )
    return float(np.clip(score, 0, 1))
