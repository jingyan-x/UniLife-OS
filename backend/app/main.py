from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .core.config import API_VERSION, DEV_ORIGINS
from .models.contracts import HealthResponse


app = FastAPI(title="UniLife OS", version=API_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(DEV_ORIGINS),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Last-Event-ID"],
)


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse()
