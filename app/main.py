from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query
from fastapi.middleware.cors import CORSMiddleware
from jose import jwt, JWTError

from app.neo4j_client import init_driver, close_driver
from app.redis_client import redis_client
from app.database import engine, Base
from app.websocket.manager import manager
from app.config import settings

# Routers
from app.routers import complaints, auth, twin, infrastructure, trust, seed_status, voice, grief, clusters, strikelist, chat, jobs, routing

# Background jobs
from app.jobs.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("🚀 NagarMirror backend starting...")
    await init_driver()
    await redis_client.ping()
    print("✅ Redis connected")

    # Import all models so SQLAlchemy registers them before create_all
    from app.models import complaint, user, trust_ledger, ward  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("✅ PostgreSQL connected, tables created")

    # Start background job scheduler
    start_scheduler()
    print("✅ Background scheduler started")

    print("✅ All systems go. NagarMirror is live.")
    yield

    print("🛑 Shutting down...")
    stop_scheduler()
    await close_driver()
    await redis_client.aclose()


app = FastAPI(
    title="NagarMirror API",
    description="Smart Public Service CRM — Municipal Corporation of India",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(complaints.router, prefix="/api/complaints", tags=["Complaints"])
app.include_router(auth.router,       prefix="/api/auth",       tags=["Auth"])
app.include_router(twin.router,       prefix="/api/twin",       tags=["City Twin"])
app.include_router(infrastructure.router, prefix="/api",        tags=["Infrastructure"])
app.include_router(trust.router,      prefix="/api",            tags=["Trust Ledger"])
app.include_router(seed_status.router, prefix="/api",           tags=["Seed Status"])
app.include_router(voice.router,      prefix="/api",            tags=["Voice"])
app.include_router(grief.router,      prefix="/api",            tags=["Grief & Alerts"])
app.include_router(clusters.router,   prefix="/api",            tags=["DNA Clusters"])
app.include_router(strikelist.router, prefix="/api",            tags=["Strike List"])
app.include_router(chat.router,       prefix="/api",            tags=["AI Chat"])
app.include_router(jobs.router,       prefix="/api",            tags=["Background Jobs"])
app.include_router(routing.router,                              tags=["Routing"])


# WebSocket with token authentication
# Frontend connects to: ws://localhost:8000/ws?token=JWT_TOKEN
@app.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket, 
    token: str = Query(default=None)
):
    # Validate token
    if not token:
        await websocket.close(code=4001, reason="Missing token")
        return
    
    try:
        payload = jwt.decode(token, settings.app_secret_key, algorithms=["HS256"])
        user_id = payload.get("sub")
        role = payload.get("role")
        if not user_id:
            await websocket.close(code=4001, reason="Invalid token")
            return
    except JWTError:
        await websocket.close(code=4001, reason="Token expired or invalid")
        return
    
    # Determine room based on role
    # Officers subscribe to ward room, citizens to personal room
    room = f"user_{user_id}"
    
    await manager.connect(websocket, room)
    print(f"🔌 WebSocket authenticated | user: {user_id} | role: {role} | room: {room}")
    
    try:
        while True:
            data = await websocket.receive_text()
            # Handle subscription messages from frontend
            try:
                import json
                msg = json.loads(data)
                if msg.get("action") == "subscribe":
                    ward_id = msg.get("ward_id")
                    if ward_id and role in ("officer", "supervisor"):
                        # Also join ward room for officers
                        ward_room = f"ward_{ward_id}"
                        await manager.connect(websocket, ward_room)
                        print(f"🔌 WebSocket subscribed to ward | room: {ward_room}")
            except json.JSONDecodeError:
                pass
    except WebSocketDisconnect:
        manager.disconnect(websocket, room)


# Legacy WebSocket endpoint for room-based connections (backwards compatibility)
@app.websocket("/ws/{room}")
async def websocket_room_endpoint(websocket: WebSocket, room: str):
    await manager.connect(websocket, room)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, room)


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "ok", "service": "NagarMirror API", "version": "1.0.0"}