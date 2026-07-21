import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import router
from .config import get_settings
from .durable_jobs import recover_expired_jobs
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
    recovered_renders = recover_stale_jobs()
    recovered_jobs = recover_expired_jobs()
    logger.info(
        "UGC Foundry OS ready; recovered_renders=%s recovered_durable_jobs=%s",
        recovered_renders,
        recovered_jobs,
    )
    yield


app = FastAPI(
    title="UGC Foundry OS API",
    version="0.1.0",
    description="Local-first content strategy, production, rendering, export and learning API.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_origin_regex=r"^http://(127\.0\.0\.1|localhost):\d+$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    request.state.request_id = request_id
    public_paths = {
        "/api/health",
    }
    is_oauth_callback = request.url.path.startswith("/api/social-accounts/") and request.url.path.endswith(
        "/oauth/callback"
    )
    is_public_grant = request.url.path.startswith("/api/public-media/")
    if (
        settings.api_bearer_nonce
        and request.url.path.startswith("/api/")
        and request.url.path not in public_paths
        and not is_oauth_callback
        and not is_public_grant
    ):
        supplied = request.headers.get("X-UGC-Foundry-Nonce")
        if supplied != settings.api_bearer_nonce:
            return JSONResponse(
                {
                    "type": "https://ugc-foundry.local/problems/unauthorized-loopback",
                    "title": "Unauthorized local API request",
                    "status": 401,
                    "detail": "The desktop launch nonce is missing or invalid.",
                    "instance": request.url.path,
                    "request_id": request_id,
                },
                status_code=401,
                media_type="application/problem+json",
            )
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
    import os

    role = os.getenv("UGC_FOUNDRY_ROLE", "api").lower()
    if role == "worker":
        from .durable_jobs import worker_main

        worker_main()
        return
    if role == "scheduler":
        from .scheduler import main as scheduler_main

        scheduler_main()
        return
    import uvicorn

    uvicorn.run(app, host=settings.app_host, port=settings.api_port, reload=False)
