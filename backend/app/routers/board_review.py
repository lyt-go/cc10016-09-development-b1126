"""展板素材签收与宣教发布 API：影像档案公开用途核对 → 签收 → 发布/换图全链路。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import (
    DisabledPeriodPayload,
    ReleasePayload,
    RevokePayload,
    SignoffPayload,
    SwapSlotPayload,
)
from app.services.board_review import board_review_service

router = APIRouter(prefix="/api/board-review", tags=["展板素材签收"])


def _unwrap(result: dict):
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.get("/photos")
def list_photos():
    """列出可用于展板核对的影像及其当前公开许可。"""
    return {"items": board_review_service.list_photos()}


@router.get("/photos/{photo_id}/license-history")
def get_license_history(photo_id: int):
    """回查影像原图批准记录（只追加许可历史）。"""
    return _unwrap(board_review_service.license_history(photo_id))


@router.post("/photos/{photo_id}/revoke")
def revoke_photo_permission(photo_id: int, payload: RevokePayload):
    """排版期收回影像公开许可。"""
    return _unwrap(board_review_service.revoke_permission(photo_id, payload.reason or ""))


@router.post("/photos/{photo_id}/disabled-period")
def set_disabled_period(photo_id: int, payload: DisabledPeriodPayload):
    """登记影像禁用期，禁用素材不得出现在对外展板。"""
    return _unwrap(
        board_review_service.set_disabled_period(photo_id, payload.until, payload.reason or "")
    )


@router.post("/signoffs")
def create_signoff(payload: SignoffPayload):
    """按图组批量发起展板素材签收，同插槽并发请求只保留一份公开许可。"""
    items = [item.model_dump() for item in payload.items]
    return _unwrap(
        board_review_service.signoff(
            payload.board_name,
            items,
            initiator=payload.initiator or "制作员",
            scope=payload.scope or "对外展板",
        )
    )


@router.get("/signoffs")
def list_signoffs(board_name: str | None = None):
    return {"items": board_review_service.list_batches(board_name)}


@router.get("/signoffs/{batch_id}")
def get_signoff(batch_id: int):
    batch = board_review_service.get_batch(batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail=f"签收批次 {batch_id} 不存在")
    return batch


@router.post("/signoffs/{batch_id}/release")
def release_board(batch_id: int, payload: ReleasePayload):
    """宣教发布资料消费签收，返回允许使用的影像与应替换插槽。"""
    return _unwrap(
        board_review_service.release(
            batch_id,
            mode=payload.mode or "partial",
            producer=payload.producer or "制作员",
            material_name=payload.material_name or "",
            scope=payload.scope or "对外展板",
        )
    )


@router.get("/releases")
def list_releases(board_name: str | None = None):
    return {"items": board_review_service.list_releases(board_name)}


@router.get("/releases/{release_id}")
def get_release(release_id: int):
    record = board_review_service.get_release(release_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"发布记录 {release_id} 不存在")
    return record


@router.post("/releases/{release_id}/swap-slot")
def swap_release_slot(release_id: int, payload: SwapSlotPayload):
    """为替换插槽换上核对通过的影像（不覆盖任何历史许可）。"""
    return _unwrap(
        board_review_service.swap_slot(
            release_id,
            payload.slot,
            payload.new_photo_id,
            operator=payload.operator or "制作员",
            scope=payload.scope or "对外展板",
        )
    )


@router.post("/releases/{release_id}/confirm")
def confirm_release(release_id: int):
    """替换图确认后继续发布，复核通过才转为已下发。"""
    return _unwrap(board_review_service.confirm_release(release_id))


@router.get("/boards/{board_name}/timeline")
def get_board_timeline(board_name: str):
    """回查展板全部签收/发布记录与冻结快照。"""
    return _unwrap(board_review_service.board_timeline(board_name))
