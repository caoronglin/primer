"""Schemas for local-first directory data discovery."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class LocalDataCatalogRequest(BaseModel):
    directory: str | None = Field(default=None, max_length=4096)

    @field_validator("directory", mode="before")
    @classmethod
    def _empty_or_null_is_the_default_root(cls, value: object) -> object:
        # "unset", `null` and "" all mean "use PRIMER_LOCAL_DATA_ROOT". Clients
        # that send an explicit null (older bundles did) must not get a 422.
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value


class LocalDataEntry(BaseModel):
    name: str
    relative_path: str
    kind: str
    size: int
    modified_at: datetime


class LocalDataCatalogResponse(BaseModel):
    root: str
    configured_root: str
    files: list[LocalDataEntry]
    counts: dict[str, int]
    truncated: bool = False
