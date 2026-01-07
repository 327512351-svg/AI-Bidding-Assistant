from __future__ import annotations

from typing import Any, Dict, Optional

from src.api.schemas import ApiError, ApiResponse


def ok(data: Any = None) -> Dict[str, Any]:
    return ApiResponse(success=True, data=data, error=None).model_dump()


def fail(*, code: str, message: str, details: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return ApiResponse(success=False, data=None, error=ApiError(code=code, message=message, details=details)).model_dump()


