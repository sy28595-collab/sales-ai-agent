from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from backend.database import init_db
from backend.routers import leads, notifications


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(
    title="Sales AI Agent",
    description="AI Lead Generation & Qualification System",
    version="1.0.0",
    lifespan=lifespan,
)
app.include_router(leads.router)
app.include_router(notifications.router)


@app.get("/")
def home() -> dict[str, str]:
    return {"message": "Sales AI Agent API is running"}
