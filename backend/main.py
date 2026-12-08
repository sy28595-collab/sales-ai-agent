from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create the SQLite tables on startup (safe to run every time).
    init_db()
    yield


app = FastAPI(
    title="Sales AI Agent",
    description="AI Lead Generation & Qualification System",
    version="1.0.0",
    lifespan=lifespan,
)

@app.get("/")
def home():
    return {"message": "Sales AI Agent API is running"}
