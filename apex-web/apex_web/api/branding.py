"""品牌化（白标）API。

GET 是公开端点（登录页需要展示机构名），PUT 仅管理员。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..core import branding as core_branding
from .auth import require_admin
from .context import get_main_db

router = APIRouter(prefix="/branding", tags=["branding"])


class BrandingUpdate(BaseModel):
    name: str | None = None
    tagline: str | None = None
    exam_name: str | None = None
    exam_date: str | None = None


@router.get("")
def get_branding() -> dict[str, Any]:
    return {"ok": True, "branding": core_branding.get_branding(get_main_db())}


@router.put("")
def update_branding(req: BrandingUpdate) -> dict[str, Any]:
    admin = require_admin()
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    try:
        branding = core_branding.set_branding(get_main_db(), updates)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    from ..core.audit import audit_log
    audit_log(get_main_db(), admin, "branding.update",
              detail="字段：" + ",".join(sorted(updates)))
    return {"ok": True, "branding": branding}
