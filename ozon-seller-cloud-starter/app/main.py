from __future__ import annotations
import os
from datetime import datetime, timezone
from typing import Any
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import String, DateTime, Integer, Text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./local.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+asyncpg://", 1)
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://", 1)

engine = create_async_engine(DATABASE_URL, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class Shop(Base):
    __tablename__ = "shops"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    client_id: Mapped[str] = mapped_column(String(100))
    # Starter intentionally does not persist API keys yet.
    api_key_env: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class SyncLog(Base):
    __tablename__ = "sync_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shop_id: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30))
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

app = FastAPI(title="Ozon Seller Data API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:8000").split(","),
    allow_credentials=True, allow_methods=["GET","POST"], allow_headers=["*"]
)

class ShopIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    client_id: str = Field(min_length=1, max_length=100)
    api_key_env: str = Field(min_length=1, max_length=100, description="Name of Railway environment variable containing this shop's API key")

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

@app.on_event("startup")
async def startup():
    await init_db()

@app.get("/health")
async def health():
    return {"ok": True, "service": "ozon-seller-api", "time": datetime.now(timezone.utc).isoformat()}

@app.get("/api/shops")
async def list_shops():
    async with Session() as db:
        rows = (await db.execute(select(Shop).order_by(Shop.id))).scalars().all()
        return [{"id": s.id, "name": s.name, "client_id": s.client_id, "credential_configured": bool(os.getenv(s.api_key_env))} for s in rows]

@app.post("/api/shops")
async def add_shop(payload: ShopIn):
    if not os.getenv(payload.api_key_env):
        raise HTTPException(400, f"Railway environment variable {payload.api_key_env} is not configured")
    async with Session() as db:
        shop = Shop(name=payload.name, client_id=payload.client_id, api_key_env=payload.api_key_env)
        db.add(shop)
        await db.commit()
        await db.refresh(shop)
        return {"id": shop.id, "name": shop.name, "client_id": shop.client_id, "credential_configured": True}

async def ozon_post(client_id: str, api_key: str, path: str, payload: dict[str, Any]) -> dict[str, Any]:
    headers = {"Client-Id": client_id, "Api-Key": api_key, "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=35) as client:
        response = await client.post("https://api-seller.ozon.ru" + path, headers=headers, json=payload)
    if response.status_code >= 400:
        # Do not return credentials or raw request headers in errors.
        raise HTTPException(502, f"Ozon API returned HTTP {response.status_code}: {response.text[:500]}")
    return response.json()

async def get_shop(shop_id: int) -> Shop:
    async with Session() as db:
        shop = await db.get(Shop, shop_id)
        if not shop:
            raise HTTPException(404, "Shop not found")
        return shop

@app.post("/api/shops/{shop_id}/test")
async def test_shop(shop_id: int):
    shop = await get_shop(shop_id)
    key = os.getenv(shop.api_key_env)
    if not key:
        raise HTTPException(400, "API key environment variable is missing")
    # Read-only seller method. Ozon Seller API authentication is per shop.
    data = await ozon_post(shop.client_id, key, "/v1/warehouse/list", {})
    return {"ok": True, "shop": shop.name, "response": data}

@app.post("/api/shops/{shop_id}/sync-orders")
async def sync_orders(shop_id: int):
    shop = await get_shop(shop_id)
    key = os.getenv(shop.api_key_env)
    if not key:
        raise HTTPException(400, "API key environment variable is missing")
    # Current FBO/FBS list endpoints. Add cursor/has_next pagination before production-scale ingestion.
    fbo = await ozon_post(shop.client_id, key, "/v3/posting/fbo/list", {
        "dir": "DESC", "filter": {"since": "2026-01-01T00:00:00Z", "to": datetime.now(timezone.utc).isoformat()},
        "limit": 100, "with": {"analytics_data": True, "financial_data": True}
    })
    fbs = await ozon_post(shop.client_id, key, "/v4/posting/fbs/list", {
        "dir": "DESC", "filter": {"since": "2026-01-01T00:00:00Z", "to": datetime.now(timezone.utc).isoformat()},
        "limit": 100, "with": {"analytics_data": True, "financial_data": True}
    })
    return {"shop": shop.name, "fbo": fbo, "fbs": fbs, "note": "Starter returns raw API payloads; next step is normalized storage, incremental cursor sync and deduplication."}

@app.get("/api/dashboard")
async def dashboard():
    # UI can consume this stable contract once the ingestion pipeline is implemented.
    return {"mode": "integration_scaffold", "shops": await list_shops(), "metrics": None,
            "message": "Connect three shop credentials and enable the scheduled ingestion worker to populate metrics."}
