from __future__ import annotations

import logging
from typing import Optional

from config.settings import settings


def setup_logging(*, level: Optional[str] = None) -> None:
    """
    统一日志初始化（尽量简单可控）：
    - 默认使用 LOG_LEVEL
    - 避免重复 basicConfig 导致无效
    """
    lvl = (level or settings.log_level or "INFO").upper()
    numeric = getattr(logging, lvl, logging.INFO)

    root = logging.getLogger()
    if root.handlers:
        root.setLevel(numeric)
        return

    logging.basicConfig(
        level=numeric,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )


