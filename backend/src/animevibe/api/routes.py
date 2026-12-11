"""API routes."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(prefix="/api")


class IndexInfo(BaseModel):
    status: Literal["ready", "missing", "model_mismatch"]


class MetaResponse(BaseModel):
    titles: int
    index: IndexInfo


@router.get("/meta")
async def get_meta() -> MetaResponse:
    """What the UI must not hard-code. A stub until the index exists (build step 6)."""
    return MetaResponse(titles=0, index=IndexInfo(status="missing"))
