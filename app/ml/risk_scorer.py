"""
Risk scorer using XGBoost + SHAP for explainable health predictions.
Predicts infrastructure node health scores with feature explanations.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# Lazy loaded models
_model = None
_explainer = None

FEATURE_NAMES = [
    "complaint_count",
    "acceleration",
    "age",
    "maintenance_gap",
    "zone_type",
    "rainfall",
    "neighbor_health",
]


def _get_model():
    """Lazy load and train the risk scorer model."""
    global _model, _explainer
    if _model is None:
        try:
            import xgboost as xgb
            import shap
            
            # Generate synthetic training data
            np.random.seed(42)
            n = 1000
            X = np.random.rand(n, 7)
            # Health score = roughly inverse of complaints + age + weather
            y = 100 - (X[:, 0] * 30 + X[:, 1] * 20 + X[:, 2] * 15 + X[:, 3] * 10 + X[:, 5] * 25)
            y = np.clip(y, 0, 100)
            
            _model = xgb.XGBRegressor(n_estimators=100, max_depth=4, random_state=42)
            _model.fit(X, y)
            _explainer = shap.TreeExplainer(_model)
            logger.info("Trained risk scorer model")
        except ImportError as e:
            logger.warning("xgboost/shap not installed: %s", e)
    return _model, _explainer


def get_risk_score(node_features: list[float]) -> dict[str, Any]:
    """
    Compute risk score for a node with SHAP explanations.
    
    Args:
        node_features: [complaint_count, acceleration, age, maintenance_gap, 
                       zone_type, rainfall, neighbor_health] - all normalized 0-1
    
    Returns:
        {
            "score": float (0-100),
            "trajectory": "worsening" | "stable" | "improving",
            "shap": {feature_name: contribution}
        }
    """
    model, explainer = _get_model()
    
    if model is None:
        # Fallback: simple weighted calculation
        return _fallback_risk_score(node_features)
    
    features = np.array(node_features).reshape(1, -1)
    score = float(model.predict(features)[0])
    score = max(0, min(100, score))
    
    # Get SHAP values for explanation
    shap_values = explainer.shap_values(features)[0]
    explanation = dict(zip(FEATURE_NAMES, [float(v) for v in shap_values]))
    
    # Determine trajectory based on acceleration feature
    if node_features[1] > 0.6:  # High complaint acceleration
        trajectory = "worsening"
    elif node_features[1] < 0.3:
        trajectory = "improving"
    else:
        trajectory = "stable"
    
    return {
        "score": round(score, 1),
        "trajectory": trajectory,
        "shap": explanation,
    }


def _fallback_risk_score(features: list[float]) -> dict[str, Any]:
    """Simple weighted fallback when ML models unavailable."""
    # Weights for each feature
    weights = [-30, -20, -15, -10, 0, -25, 10]
    score = 100 + sum(f * w for f, w in zip(features, weights))
    score = max(0, min(100, score))
    
    trajectory = "worsening" if features[1] > 0.6 else ("improving" if features[1] < 0.3 else "stable")
    
    return {
        "score": round(score, 1),
        "trajectory": trajectory,
        "shap": {name: 0.0 for name in FEATURE_NAMES},
    }
