from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from .agents.harness import Harness, Models, RequestError
from .api import router
from .campus_api import router as campus_router
from .model_api import router as model_router
from .core.config import API_VERSION, browser_origins, data_directory
from .models.contracts import (
    AgentRequest,
    ApprovalDecision,
    ApprovalReceipt,
    HealthResponse,
)
from .storage.local import Conflict, Store
from .tools.suat_edu.adapter import SUATAdapter
from .tools.suat_edu.routes import router as school_router
from .tools.suat_edu.sync import SchoolSync


def create_app(root=None, models=None, workflow=None, *, approval_timeout=600, allowed_origins=None):
    if allowed_origins is None:
        allowed_origins = browser_origins()
    async def execute(deps, request):
        from .agents.workflow import run_workflow

        return await run_workflow(deps, request)

    harness = Harness(
        Store(data_directory(root)),
        models or Models.configured(),
        workflow or execute,
        approval_timeout=approval_timeout,
    )
    school_sync = SchoolSync(harness.store, SUATAdapter())
    harness.school_sync = school_sync

    @asynccontextmanager
    async def lifespan(_app):
        yield
        await school_sync.close()
        await harness.close()

    app = FastAPI(title="UniLife OS", version=API_VERSION, lifespan=lifespan)
    app.state.harness = harness
    app.state.initial_models = harness.models
    app.state.model_info = {}
    app.state.school_sync = school_sync
    app.include_router(router)
    app.include_router(campus_router)
    app.include_router(model_router)
    app.include_router(school_router)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(allowed_origins),
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", "Last-Event-ID"],
    )

    @app.middleware("http")
    async def local_writes(request: Request, call_next):
        origin = request.headers.get("origin")
        same_local_origin = origin == str(request.base_url).rstrip("/") and request.url.hostname in {
            "127.0.0.1",
            "localhost",
            "::1",
        }
        if (
            request.method in {"POST", "PUT"}
            and origin
            and origin not in allowed_origins
            and not same_local_origin
        ):
            return JSONResponse(
                {"error": {"code": "origin_denied", "message": "不允许的浏览器来源"}}, status_code=403
            )
        return await call_next(request)

    @app.exception_handler(RequestError)
    async def business_error(_request, exc):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(_request, _exc):
        return JSONResponse(
            {"error": {"code": "invalid_request", "message": "请求字段不符合接口契约。"}}, status_code=422
        )

    @app.exception_handler(KeyError)
    async def missing(_request, _exc):
        return JSONResponse({"error": {"code": "not_found", "message": "记录不存在。"}}, status_code=404)

    @app.exception_handler(Conflict)
    async def changed(_request, _exc):
        return JSONResponse(
            {"error": {"code": "approval_conflict", "message": "记录已变化。"}}, status_code=409
        )

    @app.get("/api/health", response_model=HealthResponse)
    def health():
        return HealthResponse()

    @app.post(
        "/api/agent/stream",
        response_class=StreamingResponse,
        responses={200: {"content": {"text/event-stream": {}}}},
    )
    async def stream(request: AgentRequest, last_event_id: int = Header(0, ge=0)):
        for key in request.file_ids:
            harness.store.get("upload", key)
        run = harness.start(request, last_event_id)
        return StreamingResponse(
            run.stream(last_event_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/agent/confirm/{task_id}", response_model=ApprovalReceipt)
    async def confirm(task_id: UUID, body: ApprovalDecision):
        return harness.decide(task_id, body)

    return app


app = create_app()
