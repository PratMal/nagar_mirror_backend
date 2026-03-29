# NagarMirror Backend

Smart Public Service CRM for Indian Municipal Corporations—a Citizen Intelligence Platform where citizens file complaints (via text or voice), track resolution through a Trust Ledger, and government accountability is publicly visible.

## Quick Start

```bash
# Development (with hot reload)
docker-compose up

# Or run directly
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Server runs on `http://localhost:8000`. API docs at `/docs`.

## Environment Variables

Copy `.env.example` to `.env` and configure:
- `DATABASE_URL` — PostgreSQL with asyncpg driver (format: `postgresql+asyncpg://...`)
- `REDIS_URL` — Redis for caching grief scores and node health
- `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` — Neo4j for city infrastructure graph
- `GEMINI_API_KEY` — For NLP classification (AI stubs exist until model is ready)
- `APP_SECRET_KEY` — For JWT signing

## Architecture

### Triple Database Design

| Database    | Purpose                                           | Driver            |
|-------------|---------------------------------------------------|-------------------|
| PostgreSQL  | Users, complaints, trust ledger, wards            | SQLAlchemy async  |
| Redis       | Grief score cache, node health, session state     | aioredis          |
| Neo4j       | City infrastructure graph (drains, roads, pipes)  | neo4j async       |

### Application Structure

```
app/
├── main.py              # FastAPI app, lifespan, middleware, router mounts
├── config.py            # Pydantic Settings reads .env
├── database.py          # SQLAlchemy engine, session factory, Base class
├── neo4j_client.py      # Neo4j driver, run_query() helper
├── redis_client.py      # Redis pool, set_value/get_value helpers
├── routers/             # FastAPI routers (one per domain)
├── services/            # Business logic (called by routers)
├── models/              # SQLAlchemy ORM models
├── schemas/             # Pydantic request/response schemas
├── utils/               # Auth helpers, trust ledger utilities
├── websocket/           # ConnectionManager for real-time updates
├── jobs/                # APScheduler background jobs (hourly, nightly)
└── ml/                  # ML model wrappers (stubs until models ready)
```

### Key Domain Concepts

**Grief Score** — Measures citizen suffering from unresolved complaints. Compounds non-linearly over time. Cached in Redis, recalculated hourly. Formula factors: days unresolved, severity, zone sensitivity, affected population.

**Trust Ledger** — Append-only hash-chained audit log of all actions. Every complaint filing, resolution, dispute creates an immutable entry with SHA-256 hash linking to previous entry. Never modify entries directly—use `append_ledger_entry()`.

**SLA Deadlines** — Based on India's Right to Service Act. Different complaint types have different deadlines (Water: 7 days, Safety: 24 hours, etc.). SLA breaches tracked per complaint.

### User Roles

- `citizen` — Files complaints, confirms/disputes resolutions
- `officer` — Views ward queue, resolves complaints
- `supervisor` — Receives moral alerts, views all wards

### WebSocket Rooms

- `ward_{ward_id}` — Officers watching a specific ward
- `citizen_{citizen_id}` — Individual citizen for complaint updates

## Code Conventions

### Database Sessions

All DB operations use async sessions from `get_db()` dependency. Session auto-commits on success, rolls back on exception:

```python
from app.database import get_db

@router.get("/example")
async def example(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Model))
    return result.scalars().all()
```

### Auth Dependencies

Inject role-based access control:

```python
from app.utils.auth import get_current_user, require_officer, require_citizen

@router.post("/something")
async def something(current_user: dict = Depends(require_officer)):
    user_id = current_user["sub"]
    role = current_user["role"]
```

### ID Generation

All entities use 15-character alphanumeric IDs:

```python
from app.utils.auth import generate_id
complaint_id = generate_id()  # e.g., "C8F3K9X2M1Q7T5W"
```

### Neo4j Queries

Use `run_query()` helper for all Cypher operations:

```python
from app.neo4j_client import run_query

results = await run_query(
    "MATCH (n:Node {id: $node_id}) RETURN n",
    {"node_id": "drain_001"}
)
```

### Redis Key Naming

```
grief:score:{complaint_id}    → grief score (no TTL, cleared on close)
node:health:{node_id}         → health score (1hr TTL)
cascade:{node_id}             → cascade chain JSON (1hr TTL)
```

### Trust Ledger Writes

Always use the utility function—never insert directly:

```python
from app.utils.trust_ledger import append_ledger_entry

await append_ledger_entry(
    db=db,
    action_type="complaint_filed",
    actor_id=citizen_id,
    actor_role="citizen",
    entity_id=complaint_id,
    entity_type="complaint",
    metadata={"ward_id": ward_id}
)
```

### Pydantic Schemas

- Request schemas: `*Create`, `*Resolve`, `*Dispute`
- Response schemas: `*Response`, `*Detail`, `*Summary`
- Use `from_attributes = True` in Config for ORM model conversion

## Adding New Features

1. **New Model**: Add to `app/models/`, import in `main.py` lifespan for auto-creation
2. **New Router**: Add to `app/routers/`, mount in `main.py` with `app.include_router()`
3. **New Service**: Add to `app/services/`, keep business logic separate from routers
4. **New Schema**: Add request/response schemas to `app/schemas/`
5. **Trust Ledger Action**: Add new `action_type` string to `TrustLedgerEntry` docstring

## ML Integration Points

The codebase has stubs for ML models (see `ai_classification` in complaint service). When integrating actual models:

- Model 1: Complaint classifier → replaces stub in `file_complaint()`
- DNA Clustering: Complaint embedding + similarity → `dna_cluster_id`, `complaint_embedding`
- Cascade Prediction: Neo4j graph traversal → `cascade_chain`
