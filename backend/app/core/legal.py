"""The privacy notice and terms of use (launch-final default 6; docs/API.md "Legal").

The owner (with counsel) writes both documents as Markdown files, `privacy.md` and `terms.md`, in
`LEGAL_DIR` (default: the repository's top-level `legal/` directory). They are read once when the
app starts (`load_legal_documents`):

- `version` is the first 12 hex characters of the SHA-256 of the file's bytes, so any edit
  produces a new version and signup must accept the version the person was actually shown.
- `is_template` is true while the file still contains `TEMPLATE_MARKER`. Production refuses to
  start then (`legal_problems`); staging starts with a warning (the smoke test runs on the
  templates); development and test serve the templates with `is_template: true`, which the
  frontend shows as a placeholder banner.

A missing or unreadable file is treated as a template with empty content (production refuses).
"""

import hashlib
import logging
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from app.core.config import Settings

logger = logging.getLogger(__name__)

TEMPLATE_MARKER = "<!-- ZAMOR-LEGAL-TEMPLATE: replace before launch -->"
VERSION_LENGTH = 12
DEFAULT_LEGAL_DIR = Path(__file__).resolve().parents[3] / "legal"
"""`<repo>/legal` (this file is `<repo>/backend/app/core/legal.py`)."""


class LegalDocumentKind(StrEnum):
    PRIVACY = "privacy"
    TERMS = "terms"


@dataclass(frozen=True)
class LegalDocument:
    kind: LegalDocumentKind
    version: str
    content_markdown: str
    is_template: bool
    present: bool


@dataclass(frozen=True)
class LegalDocuments:
    privacy: LegalDocument
    terms: LegalDocument

    def get(self, kind: LegalDocumentKind) -> LegalDocument:
        return self.privacy if kind is LegalDocumentKind.PRIVACY else self.terms


def legal_dir(settings: Settings) -> Path:
    return Path(settings.legal_dir) if settings.legal_dir else DEFAULT_LEGAL_DIR


def document_version(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()[:VERSION_LENGTH]


def _load(directory: Path, kind: LegalDocumentKind) -> LegalDocument:
    path = directory / f"{kind.value}.md"
    try:
        raw = path.read_bytes()
    except OSError:
        return LegalDocument(
            kind=kind,
            version=document_version(b""),
            content_markdown="",
            is_template=True,
            present=False,
        )
    text = raw.decode("utf-8", errors="replace")
    return LegalDocument(
        kind=kind,
        version=document_version(raw),
        content_markdown=text,
        # An empty file is no more a final document than the template (placeholder banner;
        # production refuses it).
        is_template=TEMPLATE_MARKER in text or not text.strip(),
        present=True,
    )


def load_legal_documents(settings: Settings) -> LegalDocuments:
    directory = legal_dir(settings)
    return LegalDocuments(
        privacy=_load(directory, LegalDocumentKind.PRIVACY),
        terms=_load(directory, LegalDocumentKind.TERMS),
    )


def legal_problems(documents: LegalDocuments) -> list[str]:
    """Why these documents cannot be served in production (file names only)."""
    problems: list[str] = []
    for document in (documents.privacy, documents.terms):
        name = f"{document.kind.value}.md"
        if not document.present:
            problems.append(f"{name} is missing from LEGAL_DIR")
        elif not document.content_markdown.strip():
            problems.append(f"{name} is empty")
        elif document.is_template:
            problems.append(f"{name} still contains the legal template marker")
    return problems


def check_legal_documents(settings: Settings, documents: LegalDocuments) -> None:
    """Refuse to start production with a missing, empty or template legal document; warn in
    staging."""
    problems = legal_problems(documents)
    if not problems:
        return
    if settings.app_env == "production":
        raise RuntimeError(
            "Legal documents are not ready (docs/DEPLOYMENT.md 'Legal documents'): "
            + "; ".join(problems)
        )
    if settings.app_env == "staging":
        logger.warning("legal documents are templates: %s", "; ".join(problems))
