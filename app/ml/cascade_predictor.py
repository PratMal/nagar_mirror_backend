"""
Cascade predictor - Predicts downstream infrastructure failures using Neo4j graph traversal.
"""
from __future__ import annotations

import logging
from typing import Any

from app.neo4j_client import get_driver, is_db_available

logger = logging.getLogger(__name__)


async def predict_cascade(node_id: str, depth: int = 4) -> list[dict[str, Any]]:
    """
    Query Neo4j for downstream nodes that could be affected if this node fails.
    
    Args:
        node_id: The starting infrastructure node ID
        depth: How many hops to traverse (1-6)
    
    Returns:
        List of {
            "node_id": str,
            "probability": float (0-1),
            "timeline_days": int (estimated days until failure)
        }
    """
    if not is_db_available():
        # Return demo cascade
        return _demo_cascade(node_id, depth)
    
    driver = get_driver()
    async with driver.session() as session:
        result = await session.run(
            f"""
            MATCH path = (start:Infrastructure {{id: $id}})-[:AFFECTS*1..{depth}]->(downstream:Infrastructure)
            WITH downstream, length(path) as hops,
                 relationships(path)[-1].weight as edge_weight
            RETURN DISTINCT
                downstream.id as node_id,
                downstream.health_score as health_score,
                hops,
                edge_weight
            ORDER BY hops, edge_weight DESC
            """,
            id=node_id,
        )
        records = await result.data()
    
    cascade = []
    for record in records:
        hops = record["hops"]
        health = record.get("health_score", 50) or 50
        edge_weight = record.get("edge_weight", 0.5) or 0.5
        
        # Probability decays with distance, increases with low health
        base_prob = (1 - health / 100)
        prob = base_prob * (0.6 ** hops) * edge_weight
        timeline = hops * 8  # rough days estimate
        
        cascade.append({
            "node_id": record["node_id"],
            "probability": round(min(prob, 0.95), 2),
            "timeline_days": timeline,
        })
    
    return sorted(cascade, key=lambda x: -x["probability"])


def _demo_cascade(node_id: str, depth: int) -> list[dict[str, Any]]:
    """Demo cascade data when Neo4j unavailable."""
    # Generate plausible cascade based on node ID
    base_nodes = ["NODE-024", "NODE-037", "NODE-048", "NODE-059", "NODE-071"]
    cascade = []
    for i, nid in enumerate(base_nodes[:depth]):
        cascade.append({
            "node_id": nid,
            "probability": round(0.8 - (i * 0.15), 2),
            "timeline_days": (i + 1) * 8,
        })
    return cascade
