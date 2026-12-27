from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.analysis.treesitter_analyzer import TreeSitterAnalyzer
from app.api.routes import router
from app.core.config import settings
from app.core.jobs import store
from app.services.llm import ConfigurableLLMClient

app = FastAPI(
    title="Evaloryx API",
    version="1.0.0",
    description="Evidence-backed, read-only repository discovery, code intelligence, and project planning backend.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)


@app.get("/")
async def root():
    return {"name": "Evaloryx", "status": "ready", "docs": "/docs"}


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/ready")
async def readiness():
    llm_status = ConfigurableLLMClient().status(local_only=False)
    ts = TreeSitterAnalyzer()
    return {
        "status": "ready",
        "storage": type(store.storage).__name__,
        "github_token_configured": bool(settings.github_token),
        "llm_provider": llm_status.provider,
        "llm_available": llm_status.available,
        "treesitter_extensions": ts.supported_extensions(),
    }
