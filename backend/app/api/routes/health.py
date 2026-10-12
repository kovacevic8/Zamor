from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.knowledge.loader import get_knowledge_base
from app.knowledge.models import KnowledgeBase

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: str
    kb_version: str


@router.get("/health", response_model=HealthResponse)
@router.get("/api/v1/health", response_model=HealthResponse)
def health(kb: Annotated[KnowledgeBase, Depends(get_knowledge_base)]) -> HealthResponse:
    """Liveness. `/api/v1/health` is the same check under the API base path, the one the
    production reverse proxy routes to the backend (docs/DEPLOYMENT.md)."""
    return HealthResponse(status="ok", kb_version=kb.version)
