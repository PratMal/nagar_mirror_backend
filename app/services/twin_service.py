from datetime import datetime, timezone, timedelta
from app.neo4j_client import run_query, is_db_available
from app.redis_client import get_value, set_value
from app.schemas.twin import (
    NodeSummary, NodeDetail, NodesResponse,
    CascadeRisk, MorningBrief, BriefItem,
)
from app.demo_data import DEMO_NODES, DEMO_EDGES
from app.utils.auth import generate_id
import json


# ------------------------------------------------------------------
# DEMO DATA HELPERS
# ------------------------------------------------------------------

def _get_demo_nodes_for_ward(ward_id: str) -> list[NodeSummary]:
    """Get demo nodes filtered by ward. Returns all if ward not found."""
    nodes = []
    for n in DEMO_NODES:
        # Include node if ward matches or return all for common demo wards
        if (n.get("ward_id") == ward_id or 
            n.get("zone_type") == ward_id or
            ward_id in ("W7", "connaught_place", "WARD-CP-01", "all")):
            nodes.append(NodeSummary(
                node_id=n["id"],
                node_type=n.get("type", "unknown"),
                name=n.get("name", "Unknown Node"),
                lat=n.get("lat", 28.6139),
                lng=n.get("lng", 77.2090),
                health_score=n.get("health_score", 75.0),
                complaint_count=n.get("complaint_count", 0),
                zone_type=n.get("zone_type"),
            ))
    return nodes


def _get_demo_node_detail(node_id: str) -> NodeDetail | None:
    """Get demo node detail by ID."""
    for n in DEMO_NODES:
        if n.get("id") == node_id:
            health_score = n.get("health_score", 75.0)
            
            # Determine trajectory based on health
            trajectory = "stable"
            if health_score < 30:
                trajectory = "worsening"
            elif health_score > 80:
                trajectory = "recovering"
            
            # Build demo cascade chain
            cascade = _get_demo_cascade(node_id)
            
            return NodeDetail(
                node_id=n["id"],
                node_type=n.get("type", "unknown"),
                name=n.get("name", "Unknown Node"),
                lat=n.get("lat", 28.6139),
                lng=n.get("lng", 77.2090),
                health_score=health_score,
                risk_trajectory=trajectory,
                confidence="medium",
                complaint_count=n.get("complaint_count", 0),
                last_complaint_date=n.get("last_complaint_date"),
                last_maintenance_date=n.get("last_maintenance_date"),
                age_years=n.get("age_years"),
                zone_type=n.get("zone_type"),
                cascade_chain=cascade,
            )
    return None


def _get_demo_cascade(node_id: str) -> list[CascadeRisk]:
    """Get demo cascade chain for a node."""
    cascade = []
    visited = set()
    queue = [(node_id, 0)]
    
    while queue and len(cascade) < 5:
        current, depth = queue.pop(0)
        if depth > 3 or current in visited:
            continue
        visited.add(current)
        
        for edge in DEMO_EDGES:
            if edge.get("source") == current:
                target_id = edge.get("target")
                target = next((n for n in DEMO_NODES if n.get("id") == target_id), None)
                if target and target_id not in visited:
                    cascade.append(CascadeRisk(
                        node_id=target["id"],
                        node_type=target.get("type", "unknown"),
                        node_name=target.get("name", "Unknown"),
                        failure_probability=edge.get("weight", 0.5),
                        timeline_days=(depth + 1) * 5,
                    ))
                    queue.append((target_id, depth + 1))
    
    return cascade


# ------------------------------------------------------------------
# GET ALL NODES FOR A WARD
# ------------------------------------------------------------------

async def get_nodes_for_ward(ward_id: str) -> NodesResponse:
    """
    Fetch all infrastructure nodes for a ward.
    Used by the Mapbox map to render all nodes with health scores.
    """
    # If Neo4j not available, use demo data
    if not is_db_available():
        nodes = _get_demo_nodes_for_ward(ward_id)
        return NodesResponse(nodes=nodes, ward_id=ward_id, total=len(nodes))
    
    # Query Neo4j for all nodes in this ward
    cypher = """
    MATCH (n:Node)
    WHERE n.ward_id = $ward_id
    RETURN n.id AS node_id,
           n.type AS node_type,
           n.name AS name,
           n.lat AS lat,
           n.lng AS lng,
           n.health_score AS health_score,
           n.complaint_count AS complaint_count,
           n.zone_type AS zone_type
    """

    try:
        results = await run_query(cypher, {"ward_id": ward_id})
    except Exception:
        # Neo4j error — fallback to demo data
        nodes = _get_demo_nodes_for_ward(ward_id)
        return NodesResponse(nodes=nodes, ward_id=ward_id, total=len(nodes))

    # If Neo4j returns empty, fallback to demo data
    if not results:
        nodes = _get_demo_nodes_for_ward(ward_id)
        return NodesResponse(nodes=nodes, ward_id=ward_id, total=len(nodes))

    nodes = []
    for record in results:
        # Try to get fresh health score from Redis first
        cached_score = await get_value(f"node:health:{record['node_id']}")
        health_score = float(cached_score) if cached_score else (record.get("health_score") or 75.0)

        nodes.append(NodeSummary(
            node_id=record["node_id"],
            node_type=record.get("node_type", "unknown"),
            name=record.get("name", "Unknown Node"),
            lat=record.get("lat", 0.0),
            lng=record.get("lng", 0.0),
            health_score=health_score,
            complaint_count=record.get("complaint_count", 0),
            zone_type=record.get("zone_type"),
        ))

    return NodesResponse(
        nodes=nodes,
        ward_id=ward_id,
        total=len(nodes),
    )


# ------------------------------------------------------------------
# GET SINGLE NODE DETAIL WITH CASCADE CHAIN
# ------------------------------------------------------------------

async def get_node_detail(node_id: str) -> NodeDetail | None:
    """
    Fetch full node detail including cascade chain.
    Cascade chain shows downstream nodes at risk if this node fails.
    """
    # If Neo4j not available, use demo data
    if not is_db_available():
        return _get_demo_node_detail(node_id)
    
    # Get node from Neo4j
    cypher = """
    MATCH (n:Node {id: $node_id})
    RETURN n.id AS node_id,
           n.type AS node_type,
           n.name AS name,
           n.lat AS lat,
           n.lng AS lng,
           n.health_score AS health_score,
           n.complaint_count AS complaint_count,
           n.last_complaint_date AS last_complaint_date,
           n.last_maintenance_date AS last_maintenance_date,
           n.age_years AS age_years,
           n.zone_type AS zone_type
    """

    try:
        results = await run_query(cypher, {"node_id": node_id})
    except Exception:
        # Neo4j error - try demo data
        return _get_demo_node_detail(node_id)

    if not results:
        # Node not in Neo4j - try demo data
        return _get_demo_node_detail(node_id)

    record = results[0]

    # Get fresh health score from Redis
    cached_score = await get_value(f"node:health:{node_id}")
    health_score = float(cached_score) if cached_score else (record.get("health_score") or 75.0)

    # Get cached cascade chain from Redis (computed by Model 3)
    cascade_chain = []
    cached_cascade = await get_value(f"cascade:{node_id}")
    if cached_cascade:
        try:
            cascade_data = json.loads(cached_cascade)
            cascade_chain = [CascadeRisk(**item) for item in cascade_data]
        except (json.JSONDecodeError, KeyError):
            pass

    # If no cached cascade, compute from Neo4j graph traversal
    if not cascade_chain and health_score < 40:
        cascade_chain = await _compute_cascade_chain(node_id)

    # Determine risk trajectory (would come from Model 2 in production)
    trajectory = "stable"
    if health_score < 30:
        trajectory = "worsening"
    elif health_score > 80:
        trajectory = "recovering"

    return NodeDetail(
        node_id=record["node_id"],
        node_type=record.get("node_type", "unknown"),
        name=record.get("name", "Unknown Node"),
        lat=record.get("lat", 0.0),
        lng=record.get("lng", 0.0),
        health_score=health_score,
        risk_trajectory=trajectory,
        confidence="medium",
        complaint_count=record.get("complaint_count", 0),
        last_complaint_date=record.get("last_complaint_date"),
        last_maintenance_date=record.get("last_maintenance_date"),
        age_years=record.get("age_years"),
        zone_type=record.get("zone_type"),
        cascade_chain=cascade_chain,
    )


async def _compute_cascade_chain(node_id: str, depth: int = 4) -> list[CascadeRisk]:
    """
    Traverse Neo4j graph to find downstream nodes at risk.
    This is a stub — Model 3 (Cascade Predictor) will replace this.
    
    Ajitesh will provide the actual graph traversal query.
    """
    cypher = """
    MATCH (start:Node {id: $node_id})-[r:RISK_PROPAGATION*1..4]->(downstream:Node)
    RETURN downstream.id AS node_id,
           downstream.type AS node_type,
           downstream.name AS name,
           r[-1].weight AS probability,
           length(r) * 5 AS timeline_days
    LIMIT 5
    """

    try:
        results = await run_query(cypher, {"node_id": node_id})
    except Exception:
        return []

    cascade = []
    for record in results:
        cascade.append(CascadeRisk(
            node_id=record["node_id"],
            node_type=record.get("node_type", "unknown"),
            node_name=record.get("name", "Unknown"),
            failure_probability=record.get("probability", 0.5),
            timeline_days=record.get("timeline_days", 14),
        ))

    # Cache the result in Redis (1 hour TTL)
    if cascade:
        await set_value(
            f"cascade:{node_id}",
            json.dumps([c.model_dump() for c in cascade]),
            ttl_seconds=3600
        )

    return cascade


# ------------------------------------------------------------------
# MORNING HEALTH BRIEF
# ------------------------------------------------------------------

async def get_morning_brief(ward_id: str) -> MorningBrief:
    """
    Generate today's morning health brief for officers.
    
    In production:
    - Immediate Attention: nodes with health_score < 30 or recent complaint surge
    - Monitoring: nodes with health_score 30-50 or worsening trajectory
    - Resolved: nodes that improved since yesterday
    
    The AI narrative is generated by Gemini (ML team's prompt).
    """
    brief_id = f"BRIEF_{generate_id()[:10]}"
    
    # Get all nodes for this ward
    nodes_response = await get_nodes_for_ward(ward_id)
    
    immediate = []
    monitoring = []
    resolved = []
    
    for node in nodes_response.nodes:
        item = BriefItem(
            node_id=node.node_id,
            node_name=node.name,
            node_type=node.node_type,
            health_score=node.health_score,
            issue_summary=_generate_issue_summary(node),
            recommended_action=_generate_action(node),
            lat=node.lat,
            lng=node.lng,
        )
        
        if node.health_score < 30:
            immediate.append(item)
        elif node.health_score < 50:
            monitoring.append(item)
        elif node.health_score > 90:
            resolved.append(item)
    
    # Sort by health score (worst first for immediate/monitoring)
    immediate.sort(key=lambda x: x.health_score)
    monitoring.sort(key=lambda x: x.health_score)
    
    return MorningBrief(
        brief_id=brief_id,
        generated_at=datetime.now(timezone.utc),
        ward_id=ward_id,
        immediate_attention=immediate[:5],  # Top 5
        monitoring=monitoring[:5],
        resolved_since_yesterday=resolved[:5],
        ai_narrative=None,  # Gemini will generate this
    )


def _generate_issue_summary(node: NodeSummary) -> str:
    """Generate a human-readable issue summary for the brief."""
    if node.health_score < 20:
        return f"Critical condition. {node.complaint_count} complaints logged."
    elif node.health_score < 40:
        return f"Deteriorating rapidly. Requires immediate inspection."
    elif node.health_score < 60:
        return f"Below normal. {node.complaint_count} recent complaints."
    else:
        return f"Operating normally."


def _generate_action(node: NodeSummary) -> str:
    """Generate recommended action for the brief."""
    if node.health_score < 30:
        return "Dispatch inspection team within 24 hours"
    elif node.health_score < 50:
        return "Schedule inspection this week"
    else:
        return "Continue monitoring"
