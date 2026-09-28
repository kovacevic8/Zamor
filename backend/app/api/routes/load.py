from typing import Annotated

from fastapi import APIRouter, Depends

from app.knowledge.loader import get_knowledge_base
from app.knowledge.models import KnowledgeBase
from app.load_engine.regional import compute_regional_exposure
from app.load_engine.session_rpe import session_rpe_load
from app.schemas.load import SessionLoadPreview
from app.schemas.parsed_session import ParsedSession

router = APIRouter(prefix="/api/v1/load", tags=["load"])


@router.post("/preview", response_model=SessionLoadPreview)
def preview_session_load(
    session: ParsedSession,
    kb: Annotated[KnowledgeBase, Depends(get_knowledge_base)],
) -> SessionLoadPreview:
    """Compute load estimates for a parsed session without saving it."""
    srpe = (
        session_rpe_load(session.duration_min, session.session_rpe)
        if session.duration_min is not None and session.session_rpe is not None
        else None
    )
    return SessionLoadPreview(
        session_rpe_load=srpe, regional=compute_regional_exposure(session, kb)
    )
