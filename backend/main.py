import asyncio
import logging
import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.database import SessionLocal, init_db
from backend.routes.crm import router as crm_router
from backend.routes.conversation import router as conversation_router
from backend.routers import chat, leads, notifications
from backend.schemas import APIResponse
from backend.routers.lead_extraction import router as lead_extraction_router

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper()
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Starting Sales AI Agent API")
    init_db()
    logger.info("Database initialization complete")

    async def abandoned_chat_worker() -> None:
        while True:
            await asyncio.sleep(60)
            try:
                def sweep() -> int:
                    with SessionLocal() as db:
                        return chat.process_idle_conversations(db)
                processed = await asyncio.to_thread(sweep)
                if processed:
                    logger.info("Finalized %s abandoned chat(s)", processed)
            except Exception:
                logger.exception("Abandoned chat background sweep failed")

    worker = asyncio.create_task(abandoned_chat_worker())
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass
        logger.info("Sales AI Agent API shutdown complete")


app = FastAPI(
    title="Sales AI Agent",
    description="AI Lead Generation & Qualification System",
    version="1.0.0",
    lifespan=lifespan,
)

cors_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://127.0.0.1:5500,http://localhost:5500,"
        "http://127.0.0.1:3000,http://localhost:3000",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(leads.router, prefix="/api/v1")
app.include_router(notifications.router, prefix="/api/v1")
app.include_router(chat.router, prefix="/api/v1")
app.include_router(crm_router)
app.include_router(conversation_router)
app.include_router(lead_extraction_router, prefix="/api/v1")

@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(
    _request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "message": message,
            "data": None,
            "meta": {"details": jsonable_encoder(exc.detail)}
            if not isinstance(exc.detail, str)
            else None,
        },
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "message": "Request validation failed",
            "data": None,
            "meta": {"errors": jsonable_encoder(exc.errors())},
        },
    )


@app.get("/")
def home() -> APIResponse[dict[str, str]]:
    return APIResponse(
        success=True,
        message="API is running",
        data={"message": "Sales AI Agent API is running"},
    )