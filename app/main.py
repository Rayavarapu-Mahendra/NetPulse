from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_fastapi_instrumentator import Instrumentator

from app.config import NETPULSE_STORAGE
from app.db.collections import ensure_indexes
from app.db.mongo import close_mongo_client, get_mongo_db
from app.routes.devices import router
from app.routes.observability import router as observability_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
	uses_mongo = NETPULSE_STORAGE in {"mongo", "mongodb"}
	try:
		if uses_mongo:
			ensure_indexes(get_mongo_db())
		yield
	finally:
		if uses_mongo:
			close_mongo_client()


app = FastAPI(
	title="NetPulse",
	description="Network device monitoring API",
	lifespan=lifespan,
)
app.add_middleware(
	CORSMiddleware,
	allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
	allow_credentials=True,
	allow_methods=["*"],
	allow_headers=["*"],
)
app.include_router(router)
app.include_router(observability_router)
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)