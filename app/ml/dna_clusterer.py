"""
DNA Clusterer - Groups similar complaints using DBSCAN clustering.
Identifies recurring problem patterns across geography and time.
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

_model = None


def _get_embedding_model():
    """Lazy load sentence transformer model."""
    global _model
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
        except ImportError:
            logger.warning("sentence-transformers not installed")
    return _model


def cluster_complaints(complaints: list[dict]) -> list[int]:
    """
    Cluster complaints based on text similarity + GPS proximity.
    
    Args:
        complaints: List of {"id": str, "text": str, "lat": float, "lng": float, "timestamp": str}
    
    Returns:
        List of cluster labels (-1 = noise, 0, 1, 2... = cluster IDs)
    """
    if not complaints:
        return []
    
    model = _get_embedding_model()
    if model is None:
        # Fallback: no clustering
        return [-1] * len(complaints)
    
    try:
        from sklearn.cluster import DBSCAN
        
        texts = [c.get("text", "") for c in complaints]
        embeddings = model.encode(texts)
        
        # Add GPS as features (scaled to roughly match embedding magnitude)
        gps = np.array([[c.get("lat", 0) * 100, c.get("lng", 0) * 100] for c in complaints])
        features = np.hstack([embeddings, gps])
        
        clustering = DBSCAN(eps=0.5, min_samples=3).fit(features)
        return clustering.labels_.tolist()
    except ImportError:
        logger.warning("sklearn not installed for clustering")
        return [-1] * len(complaints)


def get_cluster_summary(complaints: list[dict], labels: list[int]) -> list[dict[str, Any]]:
    """
    Generate summary for each cluster.
    
    Returns:
        List of {
            "cluster_id": int,
            "size": int,
            "center_lat": float,
            "center_lng": float,
            "common_type": str,
            "complaint_ids": list[str]
        }
    """
    from collections import Counter, defaultdict
    
    clusters: dict[int, list[dict]] = defaultdict(list)
    for complaint, label in zip(complaints, labels):
        if label >= 0:  # Ignore noise (-1)
            clusters[label].append(complaint)
    
    summaries = []
    for cluster_id, members in clusters.items():
        lats = [c.get("lat", 0) for c in members]
        lngs = [c.get("lng", 0) for c in members]
        types = [c.get("type", "unknown") for c in members]
        
        summaries.append({
            "cluster_id": cluster_id,
            "size": len(members),
            "center_lat": sum(lats) / len(lats) if lats else 0,
            "center_lng": sum(lngs) / len(lngs) if lngs else 0,
            "common_type": Counter(types).most_common(1)[0][0] if types else "unknown",
            "complaint_ids": [c.get("id", "") for c in members],
        })
    
    return sorted(summaries, key=lambda x: -x["size"])
