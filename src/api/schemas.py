from __future__ import annotations

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class ApiError(BaseModel):
    code: str = Field(..., examples=["CONFIG_ERROR"])
    message: str
    details: Optional[Dict[str, Any]] = None


class ApiResponse(BaseModel):
    success: bool
    data: Optional[Any] = None
    error: Optional[ApiError] = None


