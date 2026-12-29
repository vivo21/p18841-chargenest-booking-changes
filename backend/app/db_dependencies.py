from __future__ import annotations

from fastapi import Request

from .db import get_db

__all__ = ["get_db"]
