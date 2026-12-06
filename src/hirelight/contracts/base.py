"""Building blocks shared by every contract."""

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict

# Every contract starts at version 1; a breaking change bumps it (CLAUDE.md section 8).
SchemaVersion1 = Literal[1]
SchemaVersion2 = Literal[2]
SchemaVersion3 = Literal[3]
SchemaVersion4 = Literal[4]
SchemaVersion5 = Literal[5]


class ContractModel(BaseModel):
    """Base for all shared models: unknown fields are errors, not silently dropped."""

    model_config = ConfigDict(extra="forbid")


def new_id(prefix: str) -> str:
    """Return a short readable id such as `fact_8f3a2c1d`."""
    return f"{prefix}_{uuid4().hex[:8]}"


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)
