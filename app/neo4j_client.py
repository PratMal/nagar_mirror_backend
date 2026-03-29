from neo4j import AsyncGraphDatabase, AsyncDriver
from app.config import settings
from typing import Any

# The driver manages the connection pool to Neo4j
# It's created once at app startup and closed at shutdown
_driver: AsyncDriver | None = None
_db_available: bool = False


def is_db_available() -> bool:
    """Returns True if Neo4j connection is established and healthy."""
    return _db_available and _driver is not None


def get_driver() -> AsyncDriver:
    """Returns the Neo4j driver. Call this after init_driver() has run."""
    return _driver
 
 
async def init_driver():
    """Called once at app startup in main.py lifespan."""
    global _driver, _db_available
    try:
        _driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )
        # Verify the connection works immediately
        await _driver.verify_connectivity()
        _db_available = True
        print("✅ Neo4j connected")
    except Exception as e:
        print(f"⚠️ Neo4j not available: {e}")
        _db_available = False
 
 
async def close_driver():
    """Called at app shutdown in main.py lifespan."""
    global _driver, _db_available
    if _driver:
        await _driver.close()
    _db_available = False
 
 
# ------------------------------------------------------------------
# QUERY HELPER
# All Neo4j queries go through this — keeps error handling consistent
# ------------------------------------------------------------------
 
async def run_query(cypher: str, parameters: dict = None) -> list[dict[str, Any]]:
    """
    Run a Cypher query and return results as a list of dicts.
 
    Example:
        results = await run_query(
            "MATCH (n:Node {id: $node_id}) RETURN n",
            {"node_id": "drain_001"}
        )
        node = results[0]["n"]
    """
    async with _driver.session() as session:
        result = await session.run(cypher, parameters or {})
        records = await result.data()   # converts Neo4j records → plain Python dicts
        return records
 
 
# ------------------------------------------------------------------
# CYPHER QUICK REFERENCE (read this once, refer back as needed)
# ------------------------------------------------------------------
#
# CREATE a node:
#   CREATE (n:Drain {id: "d1", health_score: 85, lat: 28.64, lng: 77.20})
#
# MATCH (find) a node:
#   MATCH (n:Node {id: $id}) RETURN n
#
# UPDATE a property:
#   MATCH (n:Node {id: $id}) SET n.health_score = $score RETURN n
#
# CREATE a relationship (edge):
#   MATCH (a:Drain {id: "d1"}), (b:Road {id: "r1"})
#   CREATE (a)-[:FLOWS_INTO {weight: 0.7}]->(b)
#
# TRAVERSE relationships (cascade chain):
#   MATCH (start:Node {id: $id})-[:RISK_PROPAGATION*1..4]->(downstream)
#   RETURN downstream, length(path) as hops
#
# ------------------------------------------------------------------
 