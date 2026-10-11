"""Phase 6 account export and deletion DTOs (docs/API.md "Account")."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints


class ExportFormat(StrEnum):
    """`GET /account/export?format=`: one JSON document, a zip of CSV files, or a PDF summary."""

    JSON = "json"
    CSV = "csv"
    PDF = "pdf"


class AccountDeleteRequest(BaseModel):
    """`POST /account/delete`. `password` is the account's current password (re-authentication;
    never stored, returned or logged); `confirm` must be exactly `DELETE`. A 422 never echoes
    either value."""

    model_config = ConfigDict(extra="forbid")

    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    confirm: Literal["DELETE"]
