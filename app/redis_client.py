import redis.asyncio as aioredis
from app.config import settings
 
# Single Redis connection pool — shared across the entire app
# decode_responses=True means values come back as strings, not bytes
redis_client = aioredis.from_url(
    settings.redis_url,
    decode_responses=True,
)
 
 
# ------------------------------------------------------------------
# CONVENIENCE HELPERS
# You'll use these patterns constantly throughout services
# ------------------------------------------------------------------
 
async def set_value(key: str, value: str, ttl_seconds: int = None):
    """Store a value. Optional TTL auto-expires the key."""
    if ttl_seconds:
        await redis_client.setex(key, ttl_seconds, value)
    else:
        await redis_client.set(key, value)
 
 
async def get_value(key: str) -> str | None:
    """Retrieve a value. Returns None if key doesn't exist."""
    return await redis_client.get(key)
 
 
async def delete_value(key: str):
    await redis_client.delete(key)
 
 
# ------------------------------------------------------------------
# KEY NAMING CONVENTIONS
# Consistent key names prevent bugs when multiple services touch Redis
# ------------------------------------------------------------------
#
# Node health score:       node:health:{node_id}           → "78.5"
# Active grief score:      grief:score:{complaint_id}      → "342.1"
# Cascade chain:           cascade:{node_id}               → JSON string
# Weather cache:           weather:forecast:{ward_id}      → JSON string
# WebSocket session:       ws:session:{officer_id}         → "connected"
#
# All TTLs:
#   Health scores   → 3600s (1 hour, refreshed by hourly job)
#   Cascade chains  → 3600s (1 hour)
#   Weather cache   → 3600s (1 hour, API is expensive)
#   Grief scores    → no TTL (cleared only when complaint resolves)
 