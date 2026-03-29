from pydantic_settings import BaseSettings
from functools import lru_cache
 
 
class Settings(BaseSettings):
    # App
    app_env: str = "development"
    app_secret_key: str = "changethis"
 
    # PostgreSQL
    database_url: str
 
    # Redis
    redis_url: str = "redis://localhost:6379"
 
    # Neo4j
    neo4j_uri: str
    neo4j_user: str = "neo4j"
    neo4j_password: str
 
    # Gemini
    gemini_api_key: str = ""
 
    # OpenWeatherMap
    openweather_api_key: str = ""
 
    # JWT
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
 
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
 
 
# @lru_cache means this function only runs ONCE — same Settings object
# is reused everywhere instead of re-reading .env on every call
@lru_cache()
def get_settings() -> Settings:
    return Settings()
 
 
# Convenience — most files just do: from app.config import settings
settings = get_settings()