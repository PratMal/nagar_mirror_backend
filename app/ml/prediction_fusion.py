"""
Prediction fusion - Combines multiple signals to predict infrastructure failure probability.
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

_model = None


def _get_model():
    """Lazy load the prediction model."""
    global _model
    if _model is None:
        try:
            from sklearn.linear_model import LogisticRegression
            
            # Generate synthetic training data
            np.random.seed(42)
            n = 500
            X = np.random.rand(n, 6)
            # Surge likely when health low + rainfall high + seasonal risk high
            prob = 1 / (1 + np.exp(-(X[:, 0] * -3 + X[:, 2] * 2 + X[:, 4] * 2 + X[:, 5] * 1.5)))
            y = (prob > 0.5 + np.random.normal(0, 0.1, n)).astype(int)
            
            _model = LogisticRegression(random_state=42)
            _model.fit(X, y)
            logger.info("Trained prediction fusion model")
        except ImportError:
            logger.warning("sklearn not installed for prediction fusion")
    return _model


def get_failure_probability(node_features: list[float]) -> float:
    """
    Predict probability of complaint surge within 7 days.
    
    Args:
        node_features: [current_health_score, health_trend_7d, rainfall_forecast,
                       days_to_monsoon, complaint_velocity, historical_seasonal_risk]
                       All normalized 0-1
    
    Returns:
        Probability (0-1) of failure/surge
    """
    model = _get_model()
    if model is None:
        # Fallback calculation
        return _fallback_probability(node_features)
    
    features = np.array(node_features).reshape(1, -1)
    prob = model.predict_proba(features)[0][1]
    return float(prob)


def _fallback_probability(features: list[float]) -> float:
    """Simple weighted fallback when ML unavailable."""
    # Weights: [health(-), trend, rainfall, monsoon, velocity, seasonal]
    weights = [-0.3, 0.1, 0.25, 0.15, 0.2, 0.2]
    score = 0.5 + sum(f * w for f, w in zip(features, weights))
    return max(0.0, min(1.0, score))


def get_bulk_predictions(nodes: list[dict]) -> list[dict[str, Any]]:
    """
    Get failure predictions for multiple nodes.
    
    Args:
        nodes: List of node dicts with health_score, complaint_count, etc.
    
    Returns:
        List of {"node_id": str, "failure_probability": float, "risk_level": str}
    """
    results = []
    for node in nodes:
        # Extract features from node data
        health = (node.get("health_score", 50) or 50) / 100
        complaints = min((node.get("complaint_count", 0) or 0) / 20, 1.0)  # Normalize to 0-1
        age = min((node.get("age_years", 5) or 5) / 30, 1.0)
        
        features = [
            1 - health,  # Invert health (low health = high risk)
            complaints * 0.5,  # Trend proxy
            0.3,  # Default rainfall
            0.5,  # Default monsoon
            complaints,  # Velocity proxy
            age * 0.5,  # Seasonal proxy from age
        ]
        
        prob = get_failure_probability(features)
        risk_level = "critical" if prob > 0.7 else ("warning" if prob > 0.4 else "normal")
        
        results.append({
            "node_id": node.get("id", "unknown"),
            "failure_probability": round(prob, 3),
            "risk_level": risk_level,
        })
    
    return sorted(results, key=lambda x: -x["failure_probability"])
