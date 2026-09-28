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
def health(kb: Annotated[KnowledgeBase, Depends(get_knowledge_base)]) -> HealthResponse:
    return HealthResponse(status="ok", kb_version=kb.version)
