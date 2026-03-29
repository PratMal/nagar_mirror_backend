from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool
from app.config import settings
 
 
# The engine is the actual connection pool to PostgreSQL
# pool_size=10 means up to 10 simultaneous DB connections
# echo=True logs every SQL query — useful in development, turn off in production
engine = create_async_engine(
    settings.database_url,
    pool_size=10,
    max_overflow=20,
    echo=(settings.app_env == "development"),
)
 
# Session factory — every DB operation happens inside a session
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,  # objects stay usable after commit
)
 
 
# Base class — all your SQLAlchemy models will inherit from this
class Base(DeclarativeBase):
    pass
 
 
# Dependency — FastAPI routers use this to get a DB session
# The `yield` makes it a context manager: session opens, you use it, it closes
# even if an exception is raised
async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()