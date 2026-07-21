import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import router
from .config import get_settings
from .rendering import recover_stale_jobs
from .schemas import ProblemDetails
from .seed import ensure_seeded

logging.basicConfig(
    level=logging.INFO,
    format='{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s"}',
)
logger = logging.getLogger("ugc_foundry")
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_seeded()
    recovered = recover_stale_jobs()
    logger.info("UGC Foundry OS ready; recovered_jobs=%s", recovered)
    yield


app = FastAPI(
    title="UGC Foundry OS API",
    version="0.1.0",
    description="Local-first content strategy, production, rendering, export and learning API.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/providers") else "private, max-age=0"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    problem = ProblemDetails(
        type="https://ugc-foundry.local/problems/validation",
        title="Request validation failed",
        status=422,
        detail="One or more fields are invalid.",
        instance=str(request.url.path),
        request_id=getattr(request.state, "request_id", None),
        errors=[{"location": list(error["loc"]), "message": error["msg"], "type": error["type"]} for error in exc.errors()],
    )
    return JSONResponse(problem.model_dump(), status_code=422, media_type="application/problem+json")


app.include_router(router)


def run() -> None:
    import uvicorn

    uvicorn.run(app, host=settings.app_host, port=settings.api_port, reload=False)
