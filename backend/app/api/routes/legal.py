"""The privacy notice and terms of use (launch final; docs/API.md "Legal"). Public, read-only:
the documents are read once at startup (`app.core.legal`)."""

from fastapi import APIRouter, Response

from app.api.deps import LegalDep, SettingsDep
from app.core.legal import LegalDocumentKind
from app.schemas.legal import LegalDocumentOut, LegalVersionsOut

router = APIRouter(prefix="/api/v1/legal", tags=["legal"])


@router.get("", response_model=LegalVersionsOut)
def legal_versions(legal: LegalDep, settings: SettingsDep, response: Response) -> LegalVersionsOut:
    """The current versions, for the signup form's acceptance fields, and whether new accounts
    are open."""
    response.headers["Cache-Control"] = "no-cache"
    return LegalVersionsOut(
        terms_version=legal.terms.version,
        privacy_version=legal.privacy.version,
        is_template=legal.terms.is_template or legal.privacy.is_template,
        signups_open=settings.signups_open,
    )


@router.get("/{kind}", response_model=LegalDocumentOut)
def legal_document(
    kind: LegalDocumentKind, legal: LegalDep, response: Response
) -> LegalDocumentOut:
    """`privacy` or `terms` as Markdown, with its version and whether it is still a template."""
    document = legal.get(kind)
    response.headers["Cache-Control"] = "no-cache"
    return LegalDocumentOut(
        version=document.version,
        content_markdown=document.content_markdown,
        is_template=document.is_template,
    )
