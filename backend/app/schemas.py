"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class SignoffItem(BaseModel):
    photo_id: int
    slot: str | None = None


class SignoffPayload(BaseModel):
    board_name: str
    items: list[SignoffItem]
    initiator: str | None = "制作员"
    scope: str | None = "对外展板"


class RevokePayload(BaseModel):
    reason: str | None = ""


class DisabledPeriodPayload(BaseModel):
    until: str
    reason: str | None = ""


class ReleasePayload(BaseModel):
    mode: str | None = "partial"
    producer: str | None = "制作员"
    material_name: str | None = ""
    scope: str | None = "对外展板"


class SwapSlotPayload(BaseModel):
    slot: str
    new_photo_id: int
    operator: str | None = "制作员"
    scope: str | None = "对外展板"
