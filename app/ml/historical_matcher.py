"""
Historical Matcher - Finds similar historical cases using vector similarity.

Compares cluster fingerprints against historical case library to find 
patterns that match current situations.
"""
from __future__ import annotations

import logging
from typing import Any
import hashlib

import numpy as np

logger = logging.getLogger(__name__)


# Demo historical cases for Karol Bagh - these would normally be in PostgreSQL with pgvector
HISTORICAL_CASES = [
    {
        "case_id": "HIST_AK_2022_08",
        "title": "Ajmal Khan Road Waterlogging - August 2022",
        "summary": "Major waterlogging event affecting 3 blocks. Started with drain complaints near Gaffar Market, escalated to road damage within 2 weeks.",
        "root_cause": "Blocked storm drain SD-14 due to construction debris accumulation",
        "resolved_in_days": 6,
        "contractor": "Sharma Construction",
        "complaint_count": 47,
        "dominant_type": "Water & Drainage",
        "ward_id": "CP-01",
        "fingerprint": [0.8, 0.6, 0.9, 0.3, 0.7, 0.5],  # spatial, temporal, type_mix, dept_spread, infra_context, seasonal
    },
    {
        "case_id": "HIST_BS_2023_03",
        "title": "Bank Street Pothole Recurrence - March 2023",
        "summary": "Chronic pothole cluster on Bank Street. Same location repaired 4 times in 18 months. Root cause was subgrade failure.",
        "root_cause": "Subgrade failure due to water seepage from adjacent drain",
        "resolved_in_days": 14,
        "contractor": "Gupta Road Works",
        "complaint_count": 23,
        "dominant_type": "Roads & Infrastructure",
        "ward_id": "CP-01",
        "fingerprint": [0.4, 0.3, 0.8, 0.2, 0.9, 0.4],
    },
    {
        "case_id": "HIST_PR_2023_07",
        "title": "Pusa Road Transformer Chain Failure - July 2023",
        "summary": "Cascade failure starting from overloaded transformer. Caused power outages affecting hospital and 2 schools.",
        "root_cause": "Overloaded transformer TX-42 during peak summer demand",
        "resolved_in_days": 2,
        "contractor": "BSES Emergency Response",
        "complaint_count": 89,
        "dominant_type": "Electricity & Utilities",
        "ward_id": "CP-01",
        "fingerprint": [0.6, 0.9, 0.7, 0.5, 0.8, 0.7],
    },
    {
        "case_id": "HIST_GZ_2024_01",
        "title": "Garbage Zone Overflow Crisis - January 2024",
        "summary": "Systematic garbage collection failure in residential blocks. Collection crew vehicle breakdown caused 5-day backlog.",
        "root_cause": "Collection vehicle breakdown + missed route reassignment",
        "resolved_in_days": 5,
        "contractor": "MCD Sanitation Wing",
        "complaint_count": 156,
        "dominant_type": "Solid Waste & Sanitation",
        "ward_id": "CP-01",
        "fingerprint": [0.7, 0.7, 0.6, 0.4, 0.3, 0.2],
    },
    {
        "case_id": "HIST_DW_2024_06",
        "title": "Dirty Water Supply - June 2024",
        "summary": "Contamination complaints converging on one supply line. Pre-outbreak detection triggered Health Dept dispatch.",
        "root_cause": "Cross-connection between sewage and water main at junction J-17",
        "resolved_in_days": 1,
        "contractor": "Jal Board Emergency",
        "complaint_count": 34,
        "dominant_type": "Water & Drainage",
        "ward_id": "CP-01",
        "fingerprint": [0.5, 0.8, 0.9, 0.6, 0.7, 0.3],
    },
]


def compute_cluster_fingerprint(cluster_data: dict[str, Any]) -> list[float]:
    """
    Compute a 6-dimensional fingerprint for a complaint cluster.
    
    Dimensions:
    1. Spatial density (how tightly clustered geographically)
    2. Temporal velocity (how fast complaints are arriving)
    3. Type homogeneity (are complaints of similar types)
    4. Department spread (how many departments involved)
    5. Infrastructure context (proximity to critical infra)
    6. Seasonal context (monsoon, summer, winter patterns)
    """
    # In production, these would be computed from actual cluster data
    # For demo, we derive from available cluster properties
    
    complaint_count = cluster_data.get("complaint_count", 1)
    avg_severity = cluster_data.get("avg_severity", 3)
    avg_grief = cluster_data.get("avg_grief_score", 50)
    dominant_type = cluster_data.get("dominant_type", "Other")
    
    # Normalize features to 0-1 range
    spatial = min(complaint_count / 20, 1.0)  # More complaints = tighter spatial clustering
    temporal = min(avg_grief / 100, 1.0)  # Higher grief = faster accumulation
    
    # Type homogeneity - single dominant type means high homogeneity
    type_map = {
        "Roads & Infrastructure": 0.8,
        "Water & Drainage": 0.9,
        "Solid Waste & Sanitation": 0.6,
        "Electricity & Utilities": 0.7,
        "Public Safety & Emergency": 0.9,
    }
    type_homo = type_map.get(dominant_type, 0.5)
    
    # Department spread - inverse of type homogeneity for simplicity
    dept_spread = 1 - (type_homo * 0.5)
    
    # Infrastructure context - severity is a proxy
    infra_context = avg_severity / 5.0
    
    # Seasonal - would check actual date, using placeholder
    import datetime
    month = datetime.datetime.now().month
    seasonal = 0.8 if month in [6, 7, 8, 9] else 0.4  # Monsoon months higher
    
    return [spatial, temporal, type_homo, dept_spread, infra_context, seasonal]


def cosine_similarity(v1: list[float], v2: list[float]) -> float:
    """Compute cosine similarity between two vectors."""
    a = np.array(v1)
    b = np.array(v2)
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8))


def find_historical_matches(
    cluster_data: dict[str, Any],
    top_k: int = 3
) -> list[dict[str, Any]]:
    """
    Find top-k historical cases that match the current cluster.
    
    Args:
        cluster_data: Current cluster with complaint_count, avg_severity, 
                     avg_grief_score, dominant_type, ward_id
        top_k: Number of matches to return
    
    Returns:
        List of matches with similarity scores and case details
    """
    # Compute fingerprint for current cluster
    current_fingerprint = compute_cluster_fingerprint(cluster_data)
    
    # Score all historical cases
    scored_cases = []
    for case in HISTORICAL_CASES:
        similarity = cosine_similarity(current_fingerprint, case["fingerprint"])
        
        # Boost similarity if same dominant type
        if case["dominant_type"] == cluster_data.get("dominant_type"):
            similarity = min(similarity * 1.15, 0.99)
        
        # Boost if same ward
        if case["ward_id"] == cluster_data.get("ward_id"):
            similarity = min(similarity * 1.05, 0.99)
        
        scored_cases.append({
            "case_id": case["case_id"],
            "title": case["title"],
            "similarity": round(similarity * 100, 1),  # As percentage
            "summary": case["summary"],
            "root_cause": case["root_cause"],
            "resolved_in_days": case["resolved_in_days"],
            "contractor": case["contractor"],
            "complaint_count": case["complaint_count"],
            "dominant_type": case["dominant_type"],
        })
    
    # Sort by similarity descending and return top k
    scored_cases.sort(key=lambda x: x["similarity"], reverse=True)
    return scored_cases[:top_k]


def get_historical_case_detail(case_id: str) -> dict[str, Any] | None:
    """Get full details of a specific historical case."""
    for case in HISTORICAL_CASES:
        if case["case_id"] == case_id:
            return {
                "case_id": case["case_id"],
                "title": case["title"],
                "summary": case["summary"],
                "root_cause": case["root_cause"],
                "resolved_in_days": case["resolved_in_days"],
                "contractor": case["contractor"],
                "complaint_count": case["complaint_count"],
                "dominant_type": case["dominant_type"],
                "ward_id": case["ward_id"],
                "lessons_learned": f"Fix the root cause ({case['root_cause']}) to prevent recurrence. "
                                  f"Resolution took {case['resolved_in_days']} days with {case['contractor']}."
            }
    return None
