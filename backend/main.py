

import os
from dotenv import load_dotenv
from contextlib import asynccontextmanager

load_dotenv()


from fastapi import FastAPI

from backend.database import init_db
from backend.routes.crm import router as crm_router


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

from fastapi.middleware.cors import CORSMiddleware


cors_origins = os.getenv(
    "CORS_ORIGINS",
    "http://127.0.0.1:5500,http://localhost:5500"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in cors_origins if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(crm_router)

@app.get("/")
def home():
    return {"message": "Sales AI Agent API is running"}