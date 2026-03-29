"""
Infrastructure router — Neo4j query endpoints for the Digital Twin.

Endpoints:
  GET  /api/infrastructure/nodes/{id}/health      → get_node_health(id)
  PUT  /api/infrastructure/nodes/{id}/health      → update_node_health(id, new_score)
  GET  /api/infrastructure/nodes/{id}/cascade     → get_cascade_chain(id, depth)
  GET  /api/infrastructure/zones/{ward_id}/nodes  → get_zone_nodes(ward_id)
  GET  /api/infrastructure/zones/{ward_id}/coordinates → compact lat/lng export
  GET  /api/infrastructure/nodes/{id}/neighbours  → direct AFFECTS connections
  GET  /api/infrastructure/graph/summary          → overall stats
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from neo4j.exceptions import SessionExpired, ServiceUnavailable
from pydantic import BaseModel, Field

from app.neo4j_client import get_driver, is_db_available
from app.demo_data import DEMO_NODES, DEMO_EDGES, DEMO_GRAPH_SUMMARY

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/infrastructure", tags=["Infrastructure"])


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------
class NodeHealth(BaseModel):
    id: str
    name: str
    type: str
    health_score: int
    lat: float
    lng: float
    age_years: int
    zone_type: str
    last_maintenance_date: str | None = None
    complaint_count: int
    status: str | None = None
    risk_level: str | None = None
    budget_allocated_lakh: float | None = None


class HealthUpdateRequest(BaseModel):
    new_score: int = Field(..., ge=0, le=100, description="New health score 0-100")
    reason: str | None = None


class CascadeNode(BaseModel):
    id: str
    name: str
    type: str
    health_score: int
    status: str | None = None
    lat: float
    lng: float
    depth: int
    edge_type: str | None = None
    edge_weight: float | None = None


class NodeCoordinate(BaseModel):
    """Compact model for Mapbox — just what map markers need."""
    id: str
    name: str
    type: str
    lat: float
    lng: float
    health_score: int
    status: str | None = None
    zone_type: str | None = None
    complaint_count: int | None = None


class NeighbourEdge(BaseModel):
    neighbour_id: str
    neighbour_name: str
    neighbour_type: str
    neighbour_health: int
    edge_type: str
    edge_weight: float
    description: str | None = None


class GraphSummary(BaseModel):
    total_nodes: int
    total_edges: int
    critical_nodes: int
    warning_nodes: int
    healthy_nodes: int
    avg_health_score: float
    top_complaint_node: str | None = None


# ---------------------------------------------------------------------------
# Helper: compute status from health score
# ---------------------------------------------------------------------------
def _compute_status(health_score: int) -> str:
    if health_score < 40:
        return "critical"
    elif health_score < 70:
        return "warning"
    return "healthy"


# ---------------------------------------------------------------------------
# Helper: find node in demo data
# ---------------------------------------------------------------------------
def _find_demo_node(node_id: str) -> dict | None:
    for node in DEMO_NODES:
        if node.get("id") == node_id:
            return node
    return None


def _demo_node_to_health(node: dict) -> NodeHealth:
    return NodeHealth(**{**node, "status": _compute_status(node.get("health_score", 50))})


# ---------------------------------------------------------------------------
# GET /nodes/{id}/health
# ---------------------------------------------------------------------------
@router.get("/nodes/{node_id}/health", response_model=NodeHealth)
async def get_node_health(node_id: str):
    """Return full health profile for a single Infrastructure node."""
    # Try demo data first if DB not available
    if not is_db_available():
        node = _find_demo_node(node_id)
        if node:
            return _demo_node_to_health(node)
        raise HTTPException(status_code=404, detail=f"Node '{node_id}' not found.")
    
    driver = get_driver()
    async with driver.session() as session:
        result = await session.run(
            """
            MATCH (n:Infrastructure {id: $id})
            RETURN n {
                .id, .name, .type, .health_score,
                .lat, .lng, .age_years, .zone_type,
                .last_maintenance_date, .complaint_count,
                .status, .risk_level, .budget_allocated_lakh
            } AS node
            """,
            id=node_id,
        )
        record = await result.single()

    if not record:
        # Fallback to demo data if Neo4j is empty
        node = _find_demo_node(node_id)
        if node:
            return _demo_node_to_health(node)
        raise HTTPException(status_code=404, detail=f"Node '{node_id}' not found.")

    return NodeHealth(**record["node"])


# ---------------------------------------------------------------------------
# PUT /nodes/{id}/health
# ---------------------------------------------------------------------------
@router.put("/nodes/{node_id}/health", response_model=NodeHealth)
async def update_node_health(node_id: str, body: HealthUpdateRequest):
    """Update health_score for a node and automatically recalculate status."""
    if not is_db_available():
        raise HTTPException(status_code=503, detail="Database not available")
    
    new_status = _compute_status(body.new_score)
    driver = get_driver()
    async with driver.session() as session:
        result = await session.run(
            """
            MATCH (n:Infrastructure {id: $id})
            SET n.health_score = $score,
                n.status = $status
            RETURN n {
                .id, .name, .type, .health_score,
                .lat, .lng, .age_years, .zone_type,
                .last_maintenance_date, .complaint_count,
                .status, .risk_level, .budget_allocated_lakh
            } AS node
            """,
            id=node_id,
            score=body.new_score,
            status=new_status,
        )
        record = await result.single()

    if not record:
        raise HTTPException(status_code=404, detail=f"Node '{node_id}' not found.")

    logger.info("Updated health_score for %s → %d (%s). Reason: %s",
                node_id, body.new_score, new_status, body.reason or "N/A")
    return NodeHealth(**record["node"])


# ---------------------------------------------------------------------------
# GET /nodes/{id}/cascade
# ---------------------------------------------------------------------------
@router.get("/nodes/{node_id}/cascade", response_model=list[CascadeNode])
async def get_cascade_chain(
    node_id: str,
    depth: int = Query(default=3, ge=1, le=6),
):
    """Get downstream nodes that could be affected if this node fails."""
    def _get_demo_cascade(nid: str, max_depth: int) -> list[CascadeNode]:
        cascade = []
        visited = set()
        queue = [(nid, 0)]
        
        while queue and len(cascade) < 10:
            current, d = queue.pop(0)
            if d > max_depth or current in visited:
                continue
            visited.add(current)
            
            for edge in DEMO_EDGES:
                if edge.get("source") == current:
                    target_id = edge.get("target")
                    target_node = next((n for n in DEMO_NODES if n.get("id") == target_id), None)
                    if target_node and target_id not in visited:
                        cascade.append(CascadeNode(
                            id=target_node["id"],
                            name=target_node.get("name", ""),
                            type=target_node.get("type", ""),
                            health_score=target_node.get("health_score", 50),
                            status=_compute_status(target_node.get("health_score", 50)),
                            lat=target_node.get("lat", 0),
                            lng=target_node.get("lng", 0),
                            depth=d + 1,
                            edge_type=edge.get("type"),
                            edge_weight=edge.get("weight", 0.5),
                        ))
                        queue.append((target_id, d + 1))
        
        return cascade
    
    if not is_db_available():
        return _get_demo_cascade(node_id, depth)
    
    driver = get_driver()
    for attempt in range(3):
        try:
            async with driver.session() as session:
                result = await session.run(
                    f"""
                    MATCH (root:Infrastructure {{id: $id}})
                    MATCH path = (root)-[r:AFFECTS*1..{depth}]->(n:Infrastructure)
                    WITH n, r, length(path) AS hop
                    ORDER BY hop
                    RETURN DISTINCT
                        n.id           AS id,
                        n.name         AS name,
                        n.type         AS type,
                        n.health_score AS health_score,
                        n.status       AS status,
                        n.lat          AS lat,
                        n.lng          AS lng,
                        hop            AS depth,
                        r[-1].type     AS edge_type,
                        r[-1].weight   AS edge_weight
                    """,
                    id=node_id,
                )
                records = await result.data()
                
                # Fallback to demo if Neo4j empty
                if not records:
                    return _get_demo_cascade(node_id, depth)
                    
                return [CascadeNode(**r) for r in records]

        except (SessionExpired, ServiceUnavailable) as e:
            if attempt == 2:
                raise HTTPException(status_code=503, detail="Database connection lost")
            await asyncio.sleep(0.5 * (attempt + 1))
    
    return _get_demo_cascade(node_id, depth)


# ---------------------------------------------------------------------------
# Helper: get demo nodes for a zone
# ---------------------------------------------------------------------------
def _get_demo_zone_nodes(ward_id: str) -> list[dict]:
    """Get demo nodes for a zone. Returns all nodes for common demo wards."""
    # For demo purposes, return all nodes for any ward request
    # This ensures the frontend always has data to display
    filtered = [
        n for n in DEMO_NODES
        if n.get("zone_type") == ward_id 
        or n.get("ward_id") == ward_id
    ]
    # If no exact match, return all demo nodes for common ward IDs
    if not filtered and ward_id in ("W7", "connaught_place", "WARD-CP-01", "all", "demo"):
        return DEMO_NODES
    # If still no match, return all nodes anyway (better than 404 for demo)
    return filtered if filtered else DEMO_NODES


# ---------------------------------------------------------------------------
# GET /zones/{ward_id}/nodes
# ---------------------------------------------------------------------------
@router.get("/zones/{ward_id}/nodes", response_model=list[NodeHealth])
async def get_zone_nodes(ward_id: str):
    """Return all Infrastructure nodes belonging to a given ward/zone."""
    if not is_db_available():
        nodes = _get_demo_zone_nodes(ward_id)
        if not nodes:
            raise HTTPException(status_code=404, detail=f"No nodes found for zone '{ward_id}'.")
        return [_demo_node_to_health(n) for n in nodes]

    try:
        driver = get_driver()
        async with driver.session() as session:
            result = await session.run(
                """
                MATCH (n:Infrastructure {zone_type: $zone})
                RETURN n {
                    .id, .name, .type, .health_score,
                    .lat, .lng, .age_years, .zone_type,
                    .last_maintenance_date, .complaint_count,
                    .status, .risk_level, .budget_allocated_lakh
                } AS node
                ORDER BY n.health_score ASC
                """,
                zone=ward_id,
            )
            rows = await result.data()
    except Exception:
        # Neo4j connection failed at runtime, fall back to demo
        rows = []

    # Fallback to demo if Neo4j returns empty or failed
    if not rows:
        nodes = _get_demo_zone_nodes(ward_id)
        if nodes:
            return [_demo_node_to_health(n) for n in nodes]
        raise HTTPException(status_code=404, detail=f"No nodes found for zone '{ward_id}'.")

    return [NodeHealth(**r["node"]) for r in rows]


# ---------------------------------------------------------------------------
# GET /zones/{ward_id}/coordinates — compact export for Mapbox
# ---------------------------------------------------------------------------
@router.get("/zones/{ward_id}/coordinates", response_model=list[NodeCoordinate])
async def get_node_coordinates(ward_id: str):
    """Compact node export for Mapbox markers."""
    def _to_coordinate(n: dict) -> NodeCoordinate:
        return NodeCoordinate(
            id=n["id"],
            name=n.get("name", ""),
            type=n.get("type", ""),
            lat=n.get("lat", 0),
            lng=n.get("lng", 0),
            health_score=n.get("health_score", 50),
            status=_compute_status(n.get("health_score", 50)),
            zone_type=n.get("zone_type"),
            complaint_count=n.get("complaint_count", 0),
        )
    
    if not is_db_available():
        nodes = _get_demo_zone_nodes(ward_id)
        if not nodes:
            raise HTTPException(status_code=404, detail=f"No nodes found for zone '{ward_id}'.")
        return [_to_coordinate(n) for n in nodes]

    driver = get_driver()
    async with driver.session() as session:
        result = await session.run(
            """
            MATCH (n:Infrastructure {zone_type: $zone})
            RETURN n.id AS id, n.name AS name, n.type AS type,
                   n.lat AS lat, n.lng AS lng,
                   n.health_score AS health_score, n.status AS status,
                   n.zone_type AS zone_type, n.complaint_count AS complaint_count
            ORDER BY n.health_score ASC
            """,
            zone=ward_id,
        )
        rows = await result.data()

    # Fallback to demo if Neo4j returns empty
    if not rows:
        nodes = _get_demo_zone_nodes(ward_id)
        if nodes:
            return [_to_coordinate(n) for n in nodes]
        raise HTTPException(status_code=404, detail=f"No nodes found for zone '{ward_id}'.")

    return [NodeCoordinate(**r) for r in rows]


# ---------------------------------------------------------------------------
# GET /nodes/{id}/neighbours
# ---------------------------------------------------------------------------
@router.get("/nodes/{node_id}/neighbours", response_model=list[NeighbourEdge])
async def get_node_neighbours(node_id: str):
    """Return all nodes directly connected to this infrastructure node."""
    def _get_demo_neighbours(nid: str) -> list[NeighbourEdge]:
        neighbours = []
        for edge in DEMO_EDGES:
            if edge.get("source") == nid:
                target = next((n for n in DEMO_NODES if n.get("id") == edge.get("target")), None)
                if target:
                    neighbours.append(NeighbourEdge(
                        neighbour_id=target["id"],
                        neighbour_name=target.get("name", ""),
                        neighbour_type=target.get("type", ""),
                        neighbour_health=target.get("health_score", 50),
                        edge_type=edge.get("type", "AFFECTS"),
                        edge_weight=edge.get("weight", 0.5),
                        description=edge.get("description"),
                    ))
        return neighbours
    
    if not is_db_available():
        return _get_demo_neighbours(node_id)
    
    driver = get_driver()
    async with driver.session() as session:
        result = await session.run(
            """
            MATCH (n:Infrastructure {id: $id})-[r:AFFECTS]->(m:Infrastructure)
            RETURN m.id       AS neighbour_id,
                   m.name     AS neighbour_name,
                   m.type     AS neighbour_type,
                   m.health_score AS neighbour_health,
                   r.type     AS edge_type,
                   r.weight   AS edge_weight,
                   r.description AS description
            ORDER BY r.weight DESC
            """,
            id=node_id,
        )
        rows = await result.data()

    # If Neo4j returns empty, try demo data
    if not rows:
        return _get_demo_neighbours(node_id)
    
    return [NeighbourEdge(**r) for r in rows]


# ---------------------------------------------------------------------------
# GET /graph/summary
# ---------------------------------------------------------------------------
@router.get("/graph/summary", response_model=GraphSummary)
async def graph_summary():
    """Return high-level statistics about the entire infrastructure graph."""
    def _compute_demo_summary() -> GraphSummary:
        if not DEMO_NODES:
            return GraphSummary(
                total_nodes=0, total_edges=0, critical_nodes=0,
                warning_nodes=0, healthy_nodes=0, avg_health_score=0,
                top_complaint_node=None,
            )
        critical = sum(1 for n in DEMO_NODES if n.get("health_score", 50) < 40)
        warning = sum(1 for n in DEMO_NODES if 40 <= n.get("health_score", 50) < 70)
        healthy = sum(1 for n in DEMO_NODES if n.get("health_score", 50) >= 70)
        avg_health = sum(n.get("health_score", 50) for n in DEMO_NODES) / len(DEMO_NODES)
        top_node = max(DEMO_NODES, key=lambda n: n.get("complaint_count", 0), default={}).get("id")
        return GraphSummary(
            total_nodes=len(DEMO_NODES),
            total_edges=len(DEMO_EDGES),
            critical_nodes=critical,
            warning_nodes=warning,
            healthy_nodes=healthy,
            avg_health_score=round(avg_health, 1),
            top_complaint_node=top_node,
        )
    
    if not is_db_available():
        return _compute_demo_summary()

    driver = get_driver()
    async with driver.session() as session:
        # First check if we have any nodes
        count_result = await session.run("MATCH (n:Infrastructure) RETURN count(n) AS cnt")
        count_rec = await count_result.single()
        
        if not count_rec or count_rec["cnt"] == 0:
            # Neo4j is empty, use demo data
            return _compute_demo_summary()
        
        result = await session.run(
            """
            MATCH (n:Infrastructure)
            WITH count(n) AS total,
                 sum(CASE WHEN n.health_score < 40 THEN 1 ELSE 0 END) AS critical,
                 sum(CASE WHEN n.health_score >= 40 AND n.health_score < 70 THEN 1 ELSE 0 END) AS warning,
                 sum(CASE WHEN n.health_score >= 70 THEN 1 ELSE 0 END) AS healthy,
                 avg(n.health_score) AS avg_health
            OPTIONAL MATCH ()-[r:AFFECTS]->()
            WITH total, critical, warning, healthy, avg_health, count(r) AS edges
            OPTIONAL MATCH (top:Infrastructure)
            WITH total, critical, warning, healthy, avg_health, edges, top
            ORDER BY top.complaint_count DESC LIMIT 1
            RETURN total, critical, warning, healthy, avg_health, edges, top.id AS top_node
            """
        )
        row = await result.single()

    if not row:
        return _compute_demo_summary()

    return GraphSummary(
        total_nodes=row["total"],
        total_edges=row["edges"] or 0,
        critical_nodes=row["critical"],
        warning_nodes=row["warning"],
        healthy_nodes=row["healthy"],
        avg_health_score=round(row["avg_health"] or 0, 1),
        top_complaint_node=row["top_node"],
    )
